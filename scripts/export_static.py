"""Export the dataset + fitted-model outputs for the pure-static (GitHub Pages) site.

Produces docs/static_site/data.json consumed by the browser-side engine in
frontend/src/engine/. Everything the browser needs is pre-computed here:
player ratings/potentials, match features and the Poisson/XGBoost fixture
outputs for every ordered pair of current teams.

Run from the project root:
    .venv\\Scripts\\python.exe scripts\\export_static.py
"""
from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))

from app import data_store  # noqa: E402
from app.services import lineup, players, simulation  # noqa: E402
from app.services.rating import MATCH_FEATURES  # noqa: E402

OUT_DIR = os.path.join(ROOT, "docs", "static_site")
OUT_FILE = os.path.join(OUT_DIR, "data.json")


def _json_safe(value):
    if isinstance(value, float):
        return None if value != value else value
    return value


def export() -> dict:
    t0 = time.time()
    cur = data_store.matches()
    cur = cur[cur["season"] == data_store.CURRENT_SEASON]
    cur_teams = data_store.current_teams()
    last_date = str(data_store.matches()["date"].max().date())

    meta = {
        "season": data_store.CURRENT_SEASON,
        "teams": cur_teams,
        "formations": lineup.formation_names(),
        "styles": [{"key": k, "label": players.STYLE_LABELS[k]}
                   for k in ["possession", "counter", "pressing", "balanced"]],
        "positions": [{"key": k, "label": v}
                      for k, v in [("GKP", "门将"), ("DEF", "后卫"), ("MID", "中场"), ("FWD", "前锋")]],
        "matches_played": int(len(cur)),
        "max_matchweek": int(cur["matchweek"].max()),
        "next_matchweek": data_store.next_matchweek(),
        "upcoming_fixtures": data_store.upcoming_fixtures(),
        "last_match_date": last_date,
    }

    # --- players with radar dimensions + potential predictions -----------------
    df = players.enriched_players()
    pcols = ["player_id", "name", "web_name", "team", "team_short", "position", "age",
             "now_cost", "total_points", "minutes", "starts", "goals", "assists",
             "xg", "xa", "xgi", "predicted_points", "potential_score", "status", "news",
             "attack", "finishing", "creativity", "defense", "availability", "potential"]
    player_rows = []
    for _, r in df.iterrows():
        rec = {c: _json_safe(r[c]) for c in pcols}
        rec["player_id"] = int(rec["player_id"])
        rec["minutes"] = int(rec["minutes"])
        rec["starts"] = int(rec["starts"])
        rec["goals"] = int(rec["goals"])
        rec["assists"] = int(rec["assists"])
        rec["age"] = float(rec["age"])
        for c in ["now_cost", "total_points", "xg", "xa", "xgi", "predicted_points",
                  "potential_score", "attack", "finishing", "creativity", "defense",
                  "availability", "potential"]:
            rec[c] = float(rec[c])
        rec["name"] = str(rec["name"] or rec["web_name"])
        rec["news"] = "" if rec["news"] is None or (isinstance(rec["news"], float) and rec["news"] != rec["news"]) else str(rec["news"])
        player_rows.append(rec)

    # --- matches (current season, for tables/scouting) -------------------------
    mcols = ["match_id", "date", "home_team", "away_team", "home_goals", "away_goals",
             "home_shots", "away_shots", "home_shots_on_target", "away_shots_on_target",
             "home_corners", "away_corners", "home_xg", "away_xg", "matchweek"]
    match_rows = []
    for _, r in cur.iterrows():
        rec = {c: _json_safe(r[c]) for c in mcols}
        rec["match_id"] = int(rec["match_id"])
        rec["home_goals"] = int(rec["home_goals"])
        rec["away_goals"] = int(rec["away_goals"])
        rec["matchweek"] = int(rec["matchweek"]) if rec["matchweek"] is not None else None
        rec["date"] = str(rec["date"])[:10]
        match_rows.append(rec)

    # --- all matches (Elo/form state for the simulation) ------------------------
    all_rows = []
    for _, r in data_store.matches().iterrows():
        all_rows.append({
            "date": str(r["date"])[:10],
            "home_team": r["home_team"], "away_team": r["away_team"],
            "home_goals": int(r["home_goals"]), "away_goals": int(r["away_goals"]),
            "home_shots": _json_safe(float(r["home_shots"])),
            "away_shots": _json_safe(float(r["away_shots"])),
            "home_shots_on_target": _json_safe(float(r["home_shots_on_target"])),
            "away_shots_on_target": _json_safe(float(r["away_shots_on_target"])),
            "home_corners": _json_safe(float(r["home_corners"])),
            "away_corners": _json_safe(float(r["away_corners"])),
            "home_xg": _json_safe(float(r["home_xg"])),
            "away_xg": _json_safe(float(r["away_xg"])),
        })

    team_style = data_store.team_style().to_dict(orient="records")
    for row in team_style:
        for k, v in list(row.items()):
            if isinstance(v, float):
                row[k] = _json_safe(v)

    # --- per-player season history + recent match log ---------------------------
    ps = data_store.player_seasons()
    seasons: dict[str, list] = {}
    for pid, g in ps.groupby("element"):
        seasons[str(int(pid))] = [
            {"season": s["season"], "total_points": int(s["total_points"]),
             "minutes": int(s["minutes"]), "goals": int(s["goals"]),
             "assists": int(s["assists"]), "xg": round(float(s["xg"]), 2),
             "xa": round(float(s["xa"]), 2)}
            for _, s in g.sort_values("season").iterrows()
        ]
    ph = data_store.player_history()
    recent: dict[str, list] = {}
    for pid, g in ph.groupby("element"):
        recent[str(int(pid))] = [
            {"round": int(x["round"]), "opponent": str(x["opponent_team"]),
             "home": bool(x["was_home"]), "minutes": int(x["minutes"]),
             "goals": int(x["goals"]), "assists": int(x["assists"]),
             "points": int(x["total_points"]), "xg": round(float(x["xg"]), 2),
             "xa": round(float(x["xa"]), 2)}
            for _, x in g.sort_values("round").tail(8).iterrows()
        ]

    # --- fixture predictions for the upcoming matchweek -------------------------
    fx = data_store.upcoming_fixtures()
    fixture_preds = []
    for r in fx:
        sim = simulation.simulate_match(r["home_team"], r["away_team"], n_sims=3000, seed=42)
        fixture_preds.append({
            "match_id": int(r["match_id"]), "matchweek": r["matchweek"],
            "date": r["date"], "home": r["home_team"], "away": r["away_team"],
            "expected_goals": sim["expected_goals"],
            "probabilities": sim["probabilities"],
        })
    fixture_predictions = {"matchweek": data_store.next_matchweek(), "fixtures": fixture_preds}

    # --- fitted model output for every ordered pair of current teams ------------
    state = simulation._state_cache()
    gm = simulation._goal_models()
    xgb_model = simulation._match_model()
    import numpy as np
    import pandas as pd
    as_of = data_store.matches()["date"].max() + pd.Timedelta(days=4)
    pair_model = {}
    for h in cur_teams:
        for a in cur_teams:
            if h == a:
                continue
            feats = simulation._fixture_features(h, a, as_of)
            X = pd.DataFrame([feats], columns=MATCH_FEATURES)
            lam_h = float(np.clip(gm["home"].predict(X)[0], 0.2, 4.5))
            lam_a = float(np.clip(gm["away"].predict(X)[0], 0.2, 4.5))
            try:
                probs = xgb_model.predict_proba(X)[0]
                xgb = [round(float(probs[0]), 4), round(float(probs[1]), 4), round(float(probs[2]), 4)]
            except Exception:  # noqa: BLE001
                xgb = [0.45, 0.25, 0.30]
            pair_model[f"{h}|{a}"] = {
                "xg_home": round(lam_h, 4),
                "xg_away": round(lam_a, 4),
                "xgb": xgb,
                "features": {k: round(float(v), 4) for k, v in feats.items()},
            }

    data = {
        "meta": meta,
        "players": player_rows,
        "matches": match_rows,
        "matches_all": all_rows,
        "team_style": team_style,
        "player_seasons": seasons,
        "player_recent": recent,
        "fixture_predictions": fixture_predictions,
        "pair_model": pair_model,
    }
    print(f"exported {len(player_rows)} players, {len(match_rows)} current matches, "
          f"{len(all_rows)} all matches, {len(pair_model)} pairs in {time.time() - t0:.1f}s")
    return data


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    data = export()
    with open(OUT_FILE, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    print(f"wrote {OUT_FILE} ({os.path.getsize(OUT_FILE) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
