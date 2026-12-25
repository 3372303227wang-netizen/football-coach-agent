"""Lineup simulator: formations, auto-pick, evaluation and slot suitability."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .. import data_store
from .features import POSITION_LABELS
from .players import RADAR_DIMS, enriched_players, player_fit

# formation -> list of slots. x: 0 (own goal) .. 100 (opponent goal), y: 0 (left) .. 100 (right)
FORMATIONS: dict[str, list[dict]] = {
    "4-3-3": [
        {"role": "GK", "pos": "GKP", "x": 6, "y": 50, "label": "门将"},
        {"role": "LB", "pos": "DEF", "x": 24, "y": 14, "label": "左后卫"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 38, "label": "中卫"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 62, "label": "中卫"},
        {"role": "RB", "pos": "DEF", "x": 24, "y": 86, "label": "右后卫"},
        {"role": "DM", "pos": "MID", "x": 42, "y": 50, "label": "后腰"},
        {"role": "CM", "pos": "MID", "x": 55, "y": 30, "label": "中场"},
        {"role": "CM", "pos": "MID", "x": 55, "y": 70, "label": "中场"},
        {"role": "LW", "pos": "FWD", "x": 80, "y": 16, "label": "左边锋"},
        {"role": "ST", "pos": "FWD", "x": 90, "y": 50, "label": "中锋"},
        {"role": "RW", "pos": "FWD", "x": 80, "y": 84, "label": "右边锋"},
    ],
    "4-4-2": [
        {"role": "GK", "pos": "GKP", "x": 6, "y": 50, "label": "门将"},
        {"role": "LB", "pos": "DEF", "x": 24, "y": 14, "label": "左后卫"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 38, "label": "中卫"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 62, "label": "中卫"},
        {"role": "RB", "pos": "DEF", "x": 24, "y": 86, "label": "右后卫"},
        {"role": "LM", "pos": "MID", "x": 52, "y": 12, "label": "左前卫"},
        {"role": "CM", "pos": "MID", "x": 48, "y": 38, "label": "中场"},
        {"role": "CM", "pos": "MID", "x": 48, "y": 62, "label": "中场"},
        {"role": "RM", "pos": "MID", "x": 52, "y": 88, "label": "右前卫"},
        {"role": "ST", "pos": "FWD", "x": 86, "y": 38, "label": "前锋"},
        {"role": "ST", "pos": "FWD", "x": 86, "y": 62, "label": "前锋"},
    ],
    "4-2-3-1": [
        {"role": "GK", "pos": "GKP", "x": 6, "y": 50, "label": "门将"},
        {"role": "LB", "pos": "DEF", "x": 24, "y": 14, "label": "左后卫"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 38, "label": "中卫"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 62, "label": "中卫"},
        {"role": "RB", "pos": "DEF", "x": 24, "y": 86, "label": "右后卫"},
        {"role": "DM", "pos": "MID", "x": 40, "y": 34, "label": "后腰"},
        {"role": "DM", "pos": "MID", "x": 40, "y": 66, "label": "后腰"},
        {"role": "LW", "pos": "MID", "x": 68, "y": 14, "label": "左边锋"},
        {"role": "AM", "pos": "MID", "x": 68, "y": 50, "label": "前腰"},
        {"role": "RW", "pos": "MID", "x": 68, "y": 86, "label": "右边锋"},
        {"role": "ST", "pos": "FWD", "x": 90, "y": 50, "label": "中锋"},
    ],
    "3-5-2": [
        {"role": "GK", "pos": "GKP", "x": 6, "y": 50, "label": "门将"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 26, "label": "中卫"},
        {"role": "CB", "pos": "DEF", "x": 16, "y": 50, "label": "中卫"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 74, "label": "中卫"},
        {"role": "LWB", "pos": "MID", "x": 50, "y": 10, "label": "左翼卫"},
        {"role": "CM", "pos": "MID", "x": 46, "y": 34, "label": "中场"},
        {"role": "DM", "pos": "MID", "x": 38, "y": 50, "label": "后腰"},
        {"role": "CM", "pos": "MID", "x": 46, "y": 66, "label": "中场"},
        {"role": "RWB", "pos": "MID", "x": 50, "y": 90, "label": "右翼卫"},
        {"role": "ST", "pos": "FWD", "x": 86, "y": 38, "label": "前锋"},
        {"role": "ST", "pos": "FWD", "x": 86, "y": 62, "label": "前锋"},
    ],
    "3-4-3": [
        {"role": "GK", "pos": "GKP", "x": 6, "y": 50, "label": "门将"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 26, "label": "中卫"},
        {"role": "CB", "pos": "DEF", "x": 16, "y": 50, "label": "中卫"},
        {"role": "CB", "pos": "DEF", "x": 18, "y": 74, "label": "中卫"},
        {"role": "LM", "pos": "MID", "x": 52, "y": 12, "label": "左前卫"},
        {"role": "CM", "pos": "MID", "x": 46, "y": 38, "label": "中场"},
        {"role": "CM", "pos": "MID", "x": 46, "y": 62, "label": "中场"},
        {"role": "RM", "pos": "MID", "x": 52, "y": 88, "label": "右前卫"},
        {"role": "LW", "pos": "FWD", "x": 80, "y": 20, "label": "左边锋"},
        {"role": "ST", "pos": "FWD", "x": 90, "y": 50, "label": "中锋"},
        {"role": "RW", "pos": "FWD", "x": 80, "y": 80, "label": "右边锋"},
    ],
    "5-3-2": [
        {"role": "GK", "pos": "GKP", "x": 6, "y": 50, "label": "门将"},
        {"role": "LWB", "pos": "DEF", "x": 28, "y": 10, "label": "左翼卫"},
        {"role": "CB", "pos": "DEF", "x": 16, "y": 30, "label": "中卫"},
        {"role": "CB", "pos": "DEF", "x": 14, "y": 50, "label": "中卫"},
        {"role": "CB", "pos": "DEF", "x": 16, "y": 70, "label": "中卫"},
        {"role": "RWB", "pos": "DEF", "x": 28, "y": 90, "label": "右翼卫"},
        {"role": "CM", "pos": "MID", "x": 48, "y": 30, "label": "中场"},
        {"role": "DM", "pos": "MID", "x": 42, "y": 50, "label": "后腰"},
        {"role": "CM", "pos": "MID", "x": 48, "y": 70, "label": "中场"},
        {"role": "ST", "pos": "FWD", "x": 86, "y": 38, "label": "前锋"},
        {"role": "ST", "pos": "FWD", "x": 86, "y": 62, "label": "前锋"},
    ],
}

# slot role -> radar weights (for choosing the best player for that slot)
ROLE_WEIGHTS: dict[str, dict[str, float]] = {
    "GK": {"defense": 0.6, "availability": 0.25, "potential": 0.15},
    "CB": {"defense": 0.55, "availability": 0.2, "potential": 0.15, "attack": 0.1},
    "LB": {"defense": 0.4, "attack": 0.25, "creativity": 0.15, "availability": 0.1, "potential": 0.1},
    "RB": {"defense": 0.4, "attack": 0.25, "creativity": 0.15, "availability": 0.1, "potential": 0.1},
    "LWB": {"defense": 0.35, "attack": 0.3, "creativity": 0.15, "availability": 0.1, "potential": 0.1},
    "RWB": {"defense": 0.35, "attack": 0.3, "creativity": 0.15, "availability": 0.1, "potential": 0.1},
    "DM": {"defense": 0.45, "creativity": 0.2, "availability": 0.2, "potential": 0.15},
    "CM": {"creativity": 0.3, "attack": 0.2, "defense": 0.2, "availability": 0.15, "potential": 0.15},
    "AM": {"creativity": 0.4, "attack": 0.3, "finishing": 0.15, "availability": 0.1, "potential": 0.05},
    "LM": {"creativity": 0.3, "attack": 0.3, "defense": 0.15, "availability": 0.15, "potential": 0.1},
    "RM": {"creativity": 0.3, "attack": 0.3, "defense": 0.15, "availability": 0.15, "potential": 0.1},
    "LW": {"attack": 0.4, "finishing": 0.25, "creativity": 0.2, "availability": 0.1, "potential": 0.05},
    "RW": {"attack": 0.4, "finishing": 0.25, "creativity": 0.2, "availability": 0.1, "potential": 0.05},
    "ST": {"attack": 0.4, "finishing": 0.35, "availability": 0.15, "potential": 0.1},
}


def formation_names() -> list[str]:
    return list(FORMATIONS.keys())


# which position groups may fill a slot, and the penalty for doing so
# (FPL classifies wingers as MIDs, so a FWD slot can be filled by a MID winger)
SLOT_POSITION_PENALTY: dict[str, dict[str, float]] = {
    "GKP": {"GKP": 0.0},
    "DEF": {"DEF": 0.0, "MID": 12.0},
    "MID": {"MID": 0.0, "FWD": 12.0, "DEF": 20.0},
    "FWD": {"FWD": 0.0, "MID": 8.0},
}


def _slot_score(player: pd.Series, slot: dict, style: str) -> float:
    penalty = SLOT_POSITION_PENALTY.get(slot["pos"], {}).get(player["position"])
    if penalty is None:
        return -1e9
    weights = ROLE_WEIGHTS.get(slot["role"], ROLE_WEIGHTS["CM"])
    score = sum(float(player[k]) * w for k, w in weights.items())
    fit = player_fit(player, style)
    score += fit["style_fit"] * 0.15
    if player["status"] != "a":
        score -= {"d": 10, "i": 25, "s": 35, "u": 35}.get(player["status"], 15)
    if player["minutes"] < 90:
        score -= 10
    return score - penalty


def auto_pick(team: str, formation: str = "4-3-3", style: str = "balanced") -> list[dict]:
    """Assign players to formation slots.

    Pass 1 fills every slot with a natural-position player (order of scarcity:
    GK, FWD, DEF, MID). Pass 2 fills remaining slots with out-of-position
    players (wingers are FPL MIDs, so a FWD slot may take a MID) at a penalty.
    """
    slots = FORMATIONS[formation]
    df = enriched_players()
    pool = df[df["team"] == team].copy()
    used: set[int] = set()
    result: list[dict | None] = [None] * len(slots)
    order = sorted(range(len(slots)), key=lambda i: (slots[i]["pos"] != "GKP", slots[i]["pos"] != "FWD",
                                                      slots[i]["pos"] != "DEF", i))
    for pass_no in (1, 2):
        for i in order:
            if result[i] is not None:
                continue
            slot = slots[i]
            best_id, best_score = None, -1e9
            for _, p in pool.iterrows():
                if int(p["player_id"]) in used:
                    continue
                if pass_no == 1 and p["position"] != slot["pos"]:
                    continue
                s = _slot_score(p, slot, style)
                if s > best_score:
                    best_id, best_score = int(p["player_id"]), s
            if best_id is None or best_score <= -1e8:
                continue
            used.add(best_id)
            result[i] = {"slot": i, "player_id": best_id, "score": round(best_score, 1)}
    for i, r in enumerate(result):
        if r is None:
            result[i] = {"slot": i, "player_id": None, "score": 0}
    return result


def _slot_out(slot: dict, idx: int) -> dict:
    return {"slot": idx, "role": slot["role"], "pos": slot["pos"], "label": slot["label"],
            "x": slot["x"], "y": slot["y"]}


def evaluate_lineup(team: str, formation: str, player_ids: list[int | None], style: str) -> dict:
    slots = FORMATIONS[formation]
    df = enriched_players().set_index("player_id")
    players_out = []
    used = set()
    warnings = []
    dims = {key: [] for key, _ in RADAR_DIMS}
    fits: list[float] = []
    valid_positions = 0
    for i, slot in enumerate(slots):
        pid = player_ids[i] if i < len(player_ids) else None
        entry = {**_slot_out(slot, i), "player": None}
        if pid is not None and pid in df.index and pid not in used:
            p = df.loc[pid]
            used.add(pid)
            fit = player_fit(p, style)
            entry["player"] = {
                "player_id": int(pid), "web_name": p["web_name"], "name": p["name"],
                "team": p["team"], "position": p["position"],
                "position_label": POSITION_LABELS.get(p["position"], p["position"]),
                "now_cost": float(p["now_cost"]), "total_points": float(p["total_points"]),
                "potential_score": float(p["potential_score"]),
                "fit_score": fit["fit_score"], "status": p["status"],
                "radar": fit["radar"],
            }
            if p["position"] != slot["pos"]:
                if SLOT_POSITION_PENALTY.get(slot["pos"], {}).get(p["position"]) is not None:
                    warnings.append(f"{p['web_name']} 客串 {slot['label']}（{POSITION_LABELS.get(p['position'], p['position'])}本位）")
                else:
                    warnings.append(f"{p['web_name']} 被放在 {slot['label']}（位置不匹配）")
            else:
                valid_positions += 1
            for key, _ in RADAR_DIMS:
                dims[key].append(float(p[key]))
            fits.append(fit["style_fit"])
            if p["status"] != "a":
                warnings.append(f"{p['web_name']} 状态为 {p['status']}，可能无法出场")
        players_out.append(entry)
    filled = sum(1 for e in players_out if e["player"])
    if filled < len(slots):
        warnings.append(f"阵容未填满（{filled}/{len(slots)}）")
    if any(e["pos"] == "GKP" and not e["player"] for e in players_out):
        warnings.append("缺少门将")
    team_style = data_store.team_style()
    ts = team_style[team_style["team"] == team]
    style_sync = float(ts.iloc[0]["possession_proxy"]) if len(ts) else 0.5

    def avg(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 1) if vals else 0.0

    evaluation = {
        "attack": avg(dims["attack"]),
        "finishing": avg(dims["finishing"]),
        "defense": avg(dims["defense"]),
        "creativity": avg(dims["creativity"]),
        "availability": avg(dims["availability"]),
        "potential": avg(dims["potential"]),
        "style_alignment": avg(fits),
        "valid_positions": valid_positions,
        "filled": filled,
        "total": len(slots),
        "team_possession_proxy": round(style_sync, 3),
    }
    return {
        "team": team, "formation": formation, "style": style,
        "players": players_out, "evaluation": evaluation, "warnings": warnings,
    }


def auto_lineup(team: str, formation: str = "4-3-3", style: str = "balanced") -> dict:
    picked = auto_pick(team, formation, style)
    ids = [p["player_id"] for p in picked]
    return evaluate_lineup(team, formation, ids, style)


def bench_and_alternatives(team: str, formation: str, player_ids: list[int | None],
                           style: str) -> dict:
    """Bench (best unused players) and a simple substitution suggestion list."""
    df = enriched_players()
    used = {p for p in player_ids if p is not None}
    pool = df[(df["team"] == team) & (~df["player_id"].isin(used))].copy()
    pool["fit"] = [player_fit(r, style)["fit_score"] for _, r in pool.iterrows()]
    pool = pool.sort_values("fit", ascending=False)
    bench = [
        {
            "player_id": int(r["player_id"]), "web_name": r["web_name"],
            "position": r["position"], "position_label": POSITION_LABELS.get(r["position"], r["position"]),
            "fit_score": round(float(r["fit"]), 1), "total_points": float(r["total_points"]),
            "now_cost": float(r["now_cost"]), "status": r["status"],
        }
        for _, r in pool.head(7).iterrows()
    ]
    return {"bench": bench}
