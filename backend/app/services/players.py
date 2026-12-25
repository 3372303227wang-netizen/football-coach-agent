"""Player profiles, radar metrics and recruitment fit scoring."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .. import data_store
from .features import POSITION_LABELS
from .potential import predict_all

POSITION_ORDER = ["GKP", "DEF", "MID", "FWD"]

# metric definitions for the radar chart: (key, label, weight in style fit)
RADAR_DIMS = [
    ("attack", "进攻威胁"),
    ("finishing", "终结效率"),
    ("creativity", "组织创造"),
    ("defense", "防守贡献"),
    ("availability", "出勤稳定"),
    ("potential", "成长潜力"),
]

# coach style -> weights on the radar dimensions
STYLE_WEIGHTS = {
    "possession": {"attack": 0.20, "finishing": 0.15, "creativity": 0.25, "defense": 0.10, "availability": 0.15, "potential": 0.15},
    "counter": {"attack": 0.25, "finishing": 0.25, "creativity": 0.10, "defense": 0.15, "availability": 0.10, "potential": 0.15},
    "pressing": {"attack": 0.15, "finishing": 0.10, "creativity": 0.10, "defense": 0.30, "availability": 0.20, "potential": 0.15},
    "balanced": {"attack": 0.20, "finishing": 0.15, "creativity": 0.15, "defense": 0.20, "availability": 0.15, "potential": 0.15},
}

STYLE_LABELS = {
    "possession": "传控",
    "counter": "防守反击",
    "pressing": "高位逼抢",
    "balanced": "均衡",
}


def _p90(df: pd.DataFrame, col: str) -> pd.Series:
    minutes = df["minutes"].clip(lower=1)
    return df[col].astype(float) / (minutes / 90.0)


@lru_cache(maxsize=1)
def enriched_players() -> pd.DataFrame:
    """Players with radar dimensions (0-100 percentile within position group)."""
    df = predict_all().copy()
    df["attack_raw"] = _p90(df, "xg") * 0.5 + _p90(df, "goals") * 0.5 + _p90(df, "xgi") * 0.3
    df["finishing_raw"] = _p90(df, "goals") * 0.5 + _p90(df, "xg") * 0.5
    df["creativity_raw"] = _p90(df, "xa") * 0.6 + _p90(df, "xgi") * 0.4
    df["defense_raw"] = _p90(df, "tackles") * 0.3 + _p90(df, "recoveries") * 0.2 + _p90(df, "dc") * 0.3 + _p90(df, "cbi") * 0.2
    # team matches played for availability
    cur = data_store.matches()
    cur = cur[cur["season"] == data_store.CURRENT_SEASON]
    played = pd.concat([cur["home_team"], cur["away_team"]]).value_counts().to_dict()
    df["team_matches"] = df["team"].map(lambda t: max(played.get(t, 16), 1))
    df["availability_raw"] = df["minutes"] / (df["team_matches"] * 90.0)
    df["potential_raw"] = df["potential_score"] / 100.0
    for key in ["attack", "finishing", "creativity", "defense", "availability", "potential"]:
        raw = df[f"{key}_raw"]
        # percentile within position group, 0-100
        df[key] = raw.groupby(df["position"]).rank(pct=True) * 100
    return df


def _record(r: pd.Series, radar: dict) -> dict:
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
        "starts": int(r["starts"]),
        "goals": int(r["goals"]),
        "assists": int(r["assists"]),
        "xg": round(float(r["xg"]), 2),
        "xa": round(float(r["xa"]), 2),
        "xgi": round(float(r["xgi"]), 2),
        "predicted_points": float(r["predicted_points"]),
        "potential_score": float(r["potential_score"]),
        "status": r["status"],
        "chance_of_playing": None if pd.isna(r["chance_of_playing"]) else int(r["chance_of_playing"]),
        "news": r["news"],
        "radar": radar,
    }


def player_profile(player_id: int) -> dict | None:
    df = enriched_players()
    row = df[df["player_id"] == player_id]
    if row.empty:
        return None
    r = row.iloc[0]
    radar = {label: round(float(r[key]), 1) for key, label in RADAR_DIMS}
    profile = _record(r, radar)
    # season history from player_seasons.csv (past seasons)
    seasons = data_store.player_seasons()
    hist = seasons[seasons["element"] == player_id].sort_values("season")
    profile["season_history"] = [
        {
            "season": s["season"],
            "total_points": int(s["total_points"]),
            "minutes": int(s["minutes"]),
            "goals": int(s["goals"]),
            "assists": int(s["assists"]),
            "xg": round(float(s["xg"]), 2),
            "xa": round(float(s["xa"]), 2),
            "start_cost": float(s["start_cost"]) / 10 if pd.notna(s["start_cost"]) else None,
            "end_cost": float(s["end_cost"]) / 10 if pd.notna(s["end_cost"]) else None,
        }
        for _, s in hist.iterrows()
    ]
    # current-season recent matches
    ph = data_store.player_history()
    recent = ph[ph["element"] == player_id].sort_values("round").tail(8)
    profile["recent_matches"] = [
        {
            "round": int(m["round"]),
            "opponent": m["opponent_team"],
            "home": bool(m["was_home"]),
            "minutes": int(m["minutes"]),
            "goals": int(m["goals"]),
            "assists": int(m["assists"]),
            "points": int(m["total_points"]),
            "xg": round(float(m["xg"]), 2),
            "xa": round(float(m["xa"]), 2),
        }
        for _, m in recent.iterrows()
    ]
    return profile


def style_fit(player: pd.Series, style: str) -> float:
    weights = STYLE_WEIGHTS.get(style, STYLE_WEIGHTS["balanced"])
    return float(sum(float(player[k]) * w for k, w in weights.items()))


def player_fit(player: pd.Series, style: str) -> dict:
    """Fit score (0-100) = style-weighted radar average, adjusted for risk."""
    base = style_fit(player, style)
    # availability penalty for injured / unavailable players
    status_penalty = {"a": 0.0, "d": 8.0, "i": 18.0, "s": 25.0, "u": 25.0}.get(player["status"], 10.0)
    fit = max(0.0, min(100.0, base - status_penalty))
    return {
        "fit_score": round(fit, 1),
        "style_fit": round(base, 1),
        "status_penalty": status_penalty,
        "radar": {label: round(float(player[key]), 1) for key, label in RADAR_DIMS},
    }


def recruit_candidates(team: str, style: str = "balanced", position: str | None = None,
                       budget: float | None = None, max_age: int | None = None,
                       exclude_own: bool = True, limit: int = 30,
                       min_minutes: int = 180) -> list[dict]:
    df = enriched_players()
    df = df[df["minutes"] >= min_minutes]
    if exclude_own:
        df = df[df["team"] != team]
    if position and position != "ALL":
        df = df[df["position"] == position]
    if budget is not None:
        df = df[df["now_cost"] <= budget]
    if max_age is not None:
        df = df[df["age"] <= max_age]
    rows = []
    for _, r in df.iterrows():
        fit = player_fit(r, style)
        rows.append({
            **_record(r, fit["radar"]),
            "fit_score": fit["fit_score"],
            "style_fit": fit["style_fit"],
            "status_penalty": fit["status_penalty"],
            "value_score": round(float(r["predicted_points"]) / max(float(r["now_cost"]), 0.5), 1),
        })
    rows.sort(key=lambda x: (x["fit_score"] * 0.7 + x["potential_score"] * 0.3), reverse=True)
    return rows[:limit]


def team_needs(team: str) -> list[dict]:
    """Squad depth by position vs. a healthy target (2 GKP / 7 DEF / 7 MID / 5 FWD)."""
    df = enriched_players()
    own = df[(df["team"] == team) & (df["minutes"] >= 180)]
    target = {"GKP": 2, "DEF": 7, "MID": 7, "FWD": 5}
    out = []
    for pos in POSITION_ORDER:
        have = int((own["position"] == pos).sum())
        need = max(0, target[pos] - have)
        out.append({
            "position": pos, "label": POSITION_LABELS[pos],
            "have": have, "target": target[pos], "need": need,
            "need_label": "充足" if need == 0 else ("需要补强" if need <= 1 else "急需补强"),
        })
    return out
