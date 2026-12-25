"""Feature engineering shared by model training and inference.

All features describe a player's *season* performance in a way that is comparable
between a full 38-game season (training) and the in-progress current season.
Rates are per 90 minutes; availability is expressed as a share of team minutes.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

POSITIONS = ["GKP", "DEF", "MID", "FWD"]

FEATURES = [
    "age",
    "cost",
    "total_points",
    "points_p90",
    "minutes_share",
    "starts_share",
    "goals_p90",
    "assists_p90",
    "xg_p90",
    "xa_p90",
    "xgi_p90",
    "xgc_p90",
    "bonus_p90",
    "bps_p90",
    "saves_p90",
    "tackles_p90",
    "recoveries_p90",
    "dc_p90",
    "cbi_p90",
    "cs_p90",
    "gc_p90",
    "yellow_p90",
    "red_p90",
    "is_GKP",
    "is_DEF",
    "is_MID",
    "is_FWD",
]

POSITION_LABELS = {
    "GKP": "门将",
    "DEF": "后卫",
    "MID": "中场",
    "FWD": "前锋",
}


def _f(v: Any, default: float = 0.0) -> float:
    try:
        if v is None or (isinstance(v, float) and np.isnan(v)) or v == "":
            return default
        return float(v)
    except Exception:  # noqa: BLE001
        return default


def season_features(row: dict, team_matches: float = 38.0, age: float | None = None,
                    shrink_k: float = 600.0) -> dict:
    """Build the model feature vector from a season stat row.

    row keys follow data/processed/player_seasons.csv:
      season, start_cost, end_cost, minutes, starts, goals, assists, clean_sheets,
      goals_conceded, saves, bonus, bps, yellow, red, xg, xa, xgi, xgc, tackles,
      recoveries, dc, cbi

    Per-90 rates are shrunk towards zero by minutes/(minutes+shrink_k) so that a
    handful of minutes (e.g. a substitute's 20-minute brace) cannot masquerade as
    an elite full-season rate. Total points and minutes share are left untouched.
    """
    minutes = _f(row.get("minutes"))
    nineties = max(minutes, 1.0) / 90.0
    team_matches = max(float(team_matches), 1.0)
    shrink = minutes / (minutes + shrink_k) if minutes > 0 else 0.0
    pos = str(row.get("position", "MID"))
    age_val = _f(age if age is not None else row.get("age"), 26.0)
    cost = _f(row.get("end_cost", row.get("cost", row.get("start_cost"))), 5.0)
    feats = {
        "age": age_val,
        "cost": cost,
        "total_points": _f(row.get("total_points")),
        "points_p90": _f(row.get("total_points")) / nineties * shrink,
        "minutes_share": min(minutes / (team_matches * 90.0), 1.0),
        "starts_share": min(_f(row.get("starts")) / team_matches, 1.0),
        "goals_p90": _f(row.get("goals")) / nineties * shrink,
        "assists_p90": _f(row.get("assists")) / nineties * shrink,
        "xg_p90": _f(row.get("xg")) / nineties * shrink,
        "xa_p90": _f(row.get("xa")) / nineties * shrink,
        "xgi_p90": _f(row.get("xgi")) / nineties * shrink,
        "xgc_p90": _f(row.get("xgc")) / nineties * shrink,
        "bonus_p90": _f(row.get("bonus")) / nineties * shrink,
        "bps_p90": _f(row.get("bps")) / nineties * shrink,
        "saves_p90": _f(row.get("saves")) / nineties * shrink,
        "tackles_p90": _f(row.get("tackles")) / nineties * shrink,
        "recoveries_p90": _f(row.get("recoveries")) / nineties * shrink,
        "dc_p90": _f(row.get("dc")) / nineties * shrink,
        "cbi_p90": _f(row.get("cbi")) / nineties * shrink,
        "cs_p90": _f(row.get("clean_sheets")) / nineties * shrink,
        "gc_p90": _f(row.get("goals_conceded")) / nineties * shrink,
        "yellow_p90": _f(row.get("yellow")) / nineties * shrink,
        "red_p90": _f(row.get("red")) / nineties * shrink,
    }
    for p in POSITIONS:
        feats[f"is_{p}"] = 1.0 if pos == p else 0.0
    return {k: float(feats[k]) for k in FEATURES}


def feature_matrix(feature_dicts: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(feature_dicts, columns=FEATURES).astype(float)
