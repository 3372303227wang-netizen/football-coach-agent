"""Potential prediction for current Premier League players.

Wraps models/potential_xgb.json (next-season FPL points, log1p target, blended
0.6 xgboost + 0.4 previous season points) and turns raw predictions into a
0-100 "potential score" plus an explainable breakdown.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

import numpy as np
import pandas as pd
import xgboost as xgb

from .. import data_store
from .features import POSITION_LABELS, feature_matrix, season_features

MAX_POINTS = 250.0


@lru_cache(maxsize=1)
def _model() -> xgb.XGBRegressor:
    model = xgb.XGBRegressor()
    model.load_model(os.path.join(data_store.MODELS_DIR, "potential_xgb.json"))
    return model


@lru_cache(maxsize=1)
def _meta() -> dict:
    return json.load(open(os.path.join(data_store.MODELS_DIR, "potential_meta.json"), encoding="utf-8"))


def _current_matches_played() -> dict[str, int]:
    cur = data_store.matches()
    cur = cur[cur["season"] == data_store.CURRENT_SEASON]
    return pd.concat([cur["home_team"], cur["away_team"]]).value_counts().to_dict()


def predict_all() -> pd.DataFrame:
    """Predict next-season points for every player in the pool.

    Returns a copy of players.csv with added columns:
      predicted_points, potential_score (0-100), blend, previous_points
    """
    df = data_store.players().copy()
    played = _current_matches_played()
    rows = []
    for _, r in df.iterrows():
        tm = max(played.get(r["team"], 16), 1)
        rows.append(season_features(r.to_dict(), team_matches=tm, age=r["age"]))
    X = feature_matrix(rows)
    pred = np.clip(np.expm1(_model().predict(X)), 0, MAX_POINTS)
    blend_w = _meta().get("blend_weights", {"xgboost": 0.6, "previous_points": 0.4})
    # "previous_points" prior: points already banked this season scaled to a full
    # 38-game season. For players with little game time this is small, which is
    # intentional: an unproven player must earn their potential through the model.
    played_vals = np.array([max(played.get(t, 16), 1) for t in df["team"]], dtype=float)
    prior = (df["total_points"].to_numpy(dtype=float) / played_vals * 38.0).clip(0, MAX_POINTS)
    blended = np.clip(blend_w["xgboost"] * pred + blend_w["previous_points"] * prior, 0, MAX_POINTS)
    df["predicted_points"] = np.round(blended, 1)
    df["potential_score"] = np.round(np.clip(blended / MAX_POINTS * 100, 0, 100), 1)
    df["previous_points"] = np.round(prior, 1)
    return df


def get_player(player_id: int) -> dict | None:
    df = predict_all()
    row = df[df["player_id"] == player_id]
    if not len(row):
        return None
    r = row.iloc[0]
    return {
        "player_id": int(r["player_id"]),
        "name": r["name"],
        "web_name": r["web_name"],
        "team": r["team"],
        "team_short": r["team_short"],
        "position": r["position"],
        "position_label": POSITION_LABELS.get(r["position"], r["position"]),
        "age": float(r["age"]),
        "now_cost": float(r["now_cost"]),
        "total_points": float(r["total_points"]),
        "minutes": int(r["minutes"]),
        "predicted_points": float(r["predicted_points"]),
        "potential_score": float(r["potential_score"]),
        "status": r["status"],
        "news": r["news"],
        "goals": int(r["goals"]),
        "assists": int(r["assists"]),
        "xg": float(r["xg"]),
        "xa": float(r["xa"]),
    }
