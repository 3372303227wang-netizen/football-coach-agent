"""Train the two XGBoost models used by the agent.

1. potential_xgb.json  -> predicts a player's *next season* FPL points from this
   season's profile (per-90 rates, availability, cost, age).
   The target is regressed on *log1p(points)* so that one breakout season does not
   dominate the squared loss; predictions are mapped back with expm1 and blended
   with a "previous season points" prior (0.7 / 0.3).
2. match_xgb.json      -> predicts pre-match H/D/A probabilities from rolling
   team form + Elo (trained on 2021/22..2025/26, tested on 2026/27).

Run:  python scripts/train_models.py
Outputs: models/*.json, models/*_meta.json
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd
import xgboost as xgb
from scipy.stats import spearmanr
from sklearn.metrics import (accuracy_score, log_loss, mean_absolute_error,
                             root_mean_squared_error)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
from app.services.features import (FEATURES, feature_matrix,  # noqa: E402
                                   season_features)
from app.services.rating import MATCH_FEATURES, build_match_dataset  # noqa: E402

PROC = os.path.join(ROOT, "data", "processed")
MODELS = os.path.join(ROOT, "models")
os.makedirs(MODELS, exist_ok=True)


def current_season() -> str:
    """Newest season in the processed matches; used as the held-out test split."""
    m = pd.read_csv(os.path.join(PROC, "matches.csv"), usecols=["season"])
    return str(m["season"].max())


def age_at(season: str, birth: str | None) -> float:
    if not birth:
        return 26.0
    end_year = 2000 + int(str(season).split("/")[1][-2:])
    end = pd.Timestamp(year=end_year, month=6, day=30)
    return round((end - pd.Timestamp(birth)).days / 365.25, 1)


# ---------------------------------------------------------------------------
# 1. potential model
# ---------------------------------------------------------------------------
def build_pairs() -> pd.DataFrame:
    seasons = pd.read_csv(os.path.join(PROC, "player_seasons.csv"))
    players = pd.read_csv(os.path.join(PROC, "players.csv"))[["player_id", "position", "birth_date"]]
    df = seasons.merge(players, left_on="element", right_on="player_id", how="left")
    rows = []
    match_seasons = set(pd.read_csv(os.path.join(PROC, "matches.csv"), usecols=["season"])["season"])
    held_out = current_season()
    labels = sorted(
        s for s in {str(x) for x in df["season"].dropna().unique()}
        if s in match_seasons and s != held_out
    )
    # 2021/22 is kept out of the training pairs (feature coverage for that
    # season is thin); pairs start from the second available season.
    transitions = list(zip(labels[1:], labels[2:]))
    for prev, nxt in transitions:
        a = df[df["season"] == prev]
        b = df[df["season"] == nxt]
        m = a.merge(b, on="element", suffixes=("", "_next"))
        m = m[m["minutes"] >= 270].copy()
        m["transition"] = f"{prev}->{nxt}"
        m["age"] = [age_at(prev, bd) for bd in m["birth_date"]]
        m["target"] = m["total_points_next"].astype(float)
        rows.append(m)
    return pd.concat(rows, ignore_index=True)


def _potential_X(pairs: pd.DataFrame) -> pd.DataFrame:
    return feature_matrix([season_features(r, team_matches=38.0, age=r["age"]) for _, r in pairs.iterrows()])


def train_potential() -> dict:
    pairs = build_pairs()
    X = _potential_X(pairs)
    y_raw = pairs["target"].to_numpy(dtype=float)
    y = np.log1p(y_raw)
    transitions = list(pairs["transition"].unique())
    test_t = transitions[-1]
    tr = pairs["transition"] != test_t
    params = dict(
        n_estimators=300, max_depth=2, learning_rate=0.03, subsample=0.9,
        colsample_bytree=0.8, reg_lambda=2.0, min_child_weight=5,
        objective="reg:squarederror", random_state=42, n_jobs=4,
    )
    model = xgb.XGBRegressor(**params)
    model.fit(X[tr], y[tr])
    pred_model = np.clip(np.expm1(model.predict(X[~tr])), 0, 300)
    prior = pairs.loc[~tr, "total_points"].to_numpy(dtype=float)
    pred = np.clip(0.6 * pred_model + 0.4 * prior, 0, 300)
    yte = y_raw[~tr]
    metrics = {
        "test_transition": test_t,
        "test_n": int((~tr).sum()),
        "train_n": int(tr.sum()),
        "mae": round(float(mean_absolute_error(yte, pred)), 2),
        "rmse": round(float(root_mean_squared_error(yte, pred)), 2),
        "spearman": round(float(spearmanr(yte, pred).statistic), 3),
        "blend_weights": {"xgboost": 0.6, "previous_points": 0.4},
        "baseline_prev_points_mae": round(float(mean_absolute_error(yte, prior)), 2),
        "baseline_prev_points_spearman": round(float(spearmanr(yte, prior).statistic), 3),
        "y_mean": round(float(yte.mean()), 1),
        "target_transform": "log1p",
    }
    # refit on every available transition for production
    final = xgb.XGBRegressor(**params)
    final.fit(X, y)
    final.save_model(os.path.join(MODELS, "potential_xgb.json"))
    meta = {
        "model": "potential",
        "target": "next_season_total_points",
        "target_transform": "log1p",
        "blend_weights": {"xgboost": 0.6, "previous_points": 0.4},
        "features": FEATURES,
        "params": params,
        "train_rows": int(len(pairs)),
        "transitions": transitions,
        "metrics": metrics,
        "trained_at": pd.Timestamp.now().isoformat(),
        "notes": f"Training pairs cover players still registered in the {current_season()} FPL player pool.",
    }
    json.dump(meta, open(os.path.join(MODELS, "potential_meta.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("potential model:", json.dumps(metrics, ensure_ascii=False))
    return meta


# ---------------------------------------------------------------------------
# 2. match outcome model (rolling form + Elo)
# ---------------------------------------------------------------------------
def train_match_model() -> dict:
    matches = pd.read_csv(os.path.join(PROC, "matches.csv"), parse_dates=["date"])
    df = build_match_dataset(matches)
    df["label"] = df["result"].map({"H": 0, "D": 1, "A": 2})
    held_out = current_season()
    train = df[df["season"] != held_out]
    test = df[df["season"] == held_out]
    Xtr, ytr = train[MATCH_FEATURES], train["label"]
    Xte, yte = test[MATCH_FEATURES], test["label"]
    params = dict(
        objective="multi:softprob", num_class=3, n_estimators=350, max_depth=4,
        learning_rate=0.04, subsample=0.85, colsample_bytree=0.85, reg_lambda=2.0,
        min_child_weight=5, random_state=42, n_jobs=4, eval_metric="mlogloss",
    )
    model = xgb.XGBClassifier(**params)
    model.fit(Xtr, ytr)
    proba = model.predict_proba(Xte)
    pred = proba.argmax(axis=1)
    odds = test[["implied_home", "implied_draw", "implied_away"]].to_numpy(dtype=float)
    metrics = {
        "test_season": held_out,
        "test_n": int(len(test)),
        "train_n": int(len(train)),
        "accuracy": round(float(accuracy_score(yte, pred)), 3),
        "log_loss": round(float(log_loss(yte, proba, labels=[0, 1, 2])), 3),
        "brier": round(float(np.mean((proba - np.eye(3)[yte.to_numpy()]) ** 2)), 4),
        "odds_baseline_log_loss": round(float(log_loss(yte, odds / odds.sum(axis=1, keepdims=True), labels=[0, 1, 2])), 3),
        "odds_baseline_accuracy": round(float(accuracy_score(yte, odds.argmax(axis=1))), 3),
        "home_win_rate_test": round(float((yte == 0).mean()), 3),
    }
    final = xgb.XGBClassifier(**params)
    final.fit(df[MATCH_FEATURES], df["label"])
    final.save_model(os.path.join(MODELS, "match_xgb.json"))
    meta = {
        "model": "match_outcome",
        "target": "H/D/A (0=home win,1=draw,2=away win)",
        "features": MATCH_FEATURES,
        "params": params,
        "train_rows": int(len(df)),
        "metrics": metrics,
        "trained_at": pd.Timestamp.now().isoformat(),
        "notes": "Features are computed from matches strictly before kick-off (no odds used).",
    }
    json.dump(meta, open(os.path.join(MODELS, "match_meta.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("match model:", json.dumps(metrics, ensure_ascii=False))
    return meta


def train_goal_models() -> dict:
    """Poisson models for expected home/away goals, used by the Monte Carlo simulator."""
    from sklearn.linear_model import PoissonRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    import joblib

    matches = pd.read_csv(os.path.join(PROC, "matches.csv"), parse_dates=["date"])
    df = build_match_dataset(matches)
    held_out = current_season()
    train = df[df["season"] != held_out]
    test = df[df["season"] == held_out]
    metrics = {"test_season": held_out, "test_n": int(len(test)), "train_n": int(len(train))}
    models = {}
    for side, target in [("home", "home_goals"), ("away", "away_goals")]:
        pipe = make_pipeline(StandardScaler(), PoissonRegressor(alpha=0.05, max_iter=2000))
        pipe.fit(train[MATCH_FEATURES], train[target])
        pred = pipe.predict(test[MATCH_FEATURES])
        metrics[f"{side}_mae"] = round(float(mean_absolute_error(test[target], pred)), 3)
        metrics[f"{side}_mean_pred"] = round(float(pred.mean()), 2)
        metrics[f"{side}_mean_actual"] = round(float(test[target].mean()), 2)
        full = make_pipeline(StandardScaler(), PoissonRegressor(alpha=0.05, max_iter=2000))
        full.fit(df[MATCH_FEATURES], df[target])
        models[side] = full
    joblib.dump(models, os.path.join(MODELS, "goal_poisson.joblib"))
    meta = {
        "model": "goal_poisson",
        "target": "home_goals / away_goals (expected goals for Monte Carlo simulation)",
        "features": MATCH_FEATURES,
        "metrics": metrics,
        "trained_at": pd.Timestamp.now().isoformat(),
    }
    json.dump(meta, open(os.path.join(MODELS, "goal_meta.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("goal model:", json.dumps(metrics, ensure_ascii=False))
    return meta


def main() -> None:
    train_potential()
    train_match_model()
    train_goal_models()
    print("models saved to", MODELS)


if __name__ == "__main__":
    main()
