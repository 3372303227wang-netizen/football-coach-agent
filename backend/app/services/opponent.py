"""Opponent scouting: recent form, style profile, weaknesses and tactical advice.

Everything is derived from data/processed/matches.csv (2026/27 season, 16 rounds
played) and team_style.csv. The "weakness" detection compares a team's numbers
with league averages and flags the areas where it concedes most.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .. import data_store


def _league_avg(df: pd.DataFrame) -> dict:
    return {
        "goals_for_pg": float(df["goals_for_pg"].mean()),
        "goals_against_pg": float(df["goals_against_pg"].mean()),
        "shots_pg": float(df["shots_pg"].mean()),
        "shots_against_pg": float(df["shots_against_pg"].mean()),
        "sot_pg": float(df["sot_pg"].mean()),
        "sot_against_pg": float(df["sot_against_pg"].mean()),
        "corners_pg": float(df["corners_pg"].mean()),
        "corners_against_pg": float(df["corners_against_pg"].mean()),
        "conversion": float(df["conversion"].mean()),
        "possession_proxy": float(df["possession_proxy"].mean()),
    }


def _team_matches(team: str, season: str = data_store.CURRENT_SEASON) -> pd.DataFrame:
    m = data_store.matches()
    m = m[m["season"] == season]
    rows = []
    for _, r in m.iterrows():
        if r["home_team"] == team or r["away_team"] == team:
            home = r["home_team"] == team
            gf = int(r["home_goals"] if home else r["away_goals"])
            ga = int(r["away_goals"] if home else r["home_goals"])
            rows.append({
                "match_id": int(r["match_id"]),
                "date": r["date"].strftime("%Y-%m-%d"),
                "opponent": r["away_team"] if home else r["home_team"],
                "home": bool(home),
                "gf": gf, "ga": ga,
                "result": "W" if gf > ga else ("D" if gf == ga else "L"),
                "points": 3 if gf > ga else (1 if gf == ga else 0),
                "xg_for": float(r["home_xg"] if home else r["away_xg"]),
                "xg_against": float(r["away_xg"] if home else r["home_xg"]),
                "shots": float(r["home_shots"] if home else r["away_shots"]),
                "shots_against": float(r["away_shots"] if home else r["home_shots"]),
                "sot": float(r["home_shots_on_target"] if home else r["away_shots_on_target"]),
                "sot_against": float(r["away_shots_on_target"] if home else r["home_shots_on_target"]),
                "corners": float(r["home_corners"] if home else r["away_corners"]),
                "corners_against": float(r["away_corners"] if home else r["home_corners"]),
                "matchweek": int(r["matchweek"]) if pd.notna(r["matchweek"]) else None,
            })
    return pd.DataFrame(rows).sort_values("date")


def _last5_summary(games: pd.DataFrame) -> dict:
    last = games.tail(5)
    return {
        "matches": last.to_dict(orient="records"),
        "wins": int((last["result"] == "W").sum()),
        "draws": int((last["result"] == "D").sum()),
        "losses": int((last["result"] == "L").sum()),
        "points": int(last["points"].sum()),
        "gf": int(last["gf"].sum()),
        "ga": int(last["ga"].sum()),
        "xg_for": round(float(last["xg_for"].sum()), 2),
        "xg_against": round(float(last["xg_against"].sum()), 2),
        "form_string": "".join(last["result"].tolist()),
    }


def _style_profile(team: str) -> dict:
    st = data_store.team_style()
    row = st[st["team"] == team]
    if not len(row):
        return {}
    r = row.iloc[0]
    return {
        "goals_for_pg": round(float(r["goals_for_pg"]), 2),
        "goals_against_pg": round(float(r["goals_against_pg"]), 2),
        "shots_pg": round(float(r["shots_pg"]), 2),
        "shots_against_pg": round(float(r["shots_against_pg"]), 2),
        "sot_pg": round(float(r["sot_pg"]), 2),
        "sot_against_pg": round(float(r["sot_against_pg"]), 2),
        "corners_pg": round(float(r["corners_pg"]), 2),
        "corners_against_pg": round(float(r["corners_against_pg"]), 2),
        "possession_proxy": round(float(r["possession_proxy"]), 3),
        "conversion": round(float(r["conversion"]), 3),
    }


def _weaknesses(team: str, games: pd.DataFrame, style: dict) -> list[dict]:
    """Flag the two or three areas where this team is most exploitable."""
    st = data_store.team_style()
    avg = _league_avg(st)
    flags: list[dict] = []

    def add(metric: str, label: str, value: float, league: float, higher_worse: bool,
            advice: str, severity: float) -> None:
        flags.append({
            "metric": metric, "label": label,
            "value": round(value, 2), "league_avg": round(league, 2),
            "severity": round(float(severity), 2),
            "advice": advice,
        })

    if style["shots_against_pg"] > avg["shots_against_pg"] * 1.08:
        sev = style["shots_against_pg"] / avg["shots_against_pg"] - 1
        add("shots_against_pg", "被射门偏多", style["shots_against_pg"], avg["shots_against_pg"],
            True, "对手每场被射门高于联赛均值，可增加禁区外远射和边路传中频率，压迫其防线出球。", sev)
    if style["sot_against_pg"] > avg["sot_against_pg"] * 1.08:
        sev = style["sot_against_pg"] / avg["sot_against_pg"] - 1
        add("sot_against_pg", "被射正偏多", style["sot_against_pg"], avg["sot_against_pg"],
            True, "被射正次数偏高说明禁区保护不足，建议安排一名后腰保护弧顶，减少对手在点球点附近的起脚。", sev)
    if style["goals_against_pg"] > avg["goals_against_pg"] * 1.1:
        sev = style["goals_against_pg"] / avg["goals_against_pg"] - 1
        add("goals_against_pg", "失球偏多", style["goals_against_pg"], avg["goals_against_pg"],
            True, "防线失球明显高于联赛平均，可针对性打其防线身后，利用速度型前锋冲击。", sev)
    if style["corners_against_pg"] > avg["corners_against_pg"] * 1.1:
        sev = style["corners_against_pg"] / avg["corners_against_pg"] - 1
        add("corners_against_pg", "被角球偏多", style["corners_against_pg"], avg["corners_against_pg"],
            True, "被角球偏多，可加强边路一对一突破制造定位球，并安排高中卫前插争顶。", sev)
    if style["possession_proxy"] > avg["possession_proxy"] * 1.06:
        sev = style["possession_proxy"] / avg["possession_proxy"] - 1
        add("possession_proxy", "控球倾向明显", style["possession_proxy"], avg["possession_proxy"],
            False, "对手喜欢控球推进，可主动让出球权、收缩中场，用快速反击打其压上后的空当。", sev)
    if style["conversion"] < avg["conversion"] * 0.9:
        sev = 1 - style["conversion"] / max(avg["conversion"], 1e-6)
        add("conversion", "进攻转化率偏低", style["conversion"], avg["conversion"],
            False, "对手把握机会能力偏弱，可适当提高防线站位，减少无谓犯规，避免送点。", sev)
    flags.sort(key=lambda x: x["severity"], reverse=True)
    return flags[:4]


def analyze_opponent(team: str, season: str = data_store.CURRENT_SEASON) -> dict:
    games = _team_matches(team, season)
    if games.empty:
        return {"team": team, "found": False}
    style = _style_profile(team)
    last5 = _last5_summary(games)
    weaknesses = _weaknesses(team, games, style)
    recent = last5["matches"]
    goals_for = sum(m["gf"] for m in recent)
    goals_against = sum(m["ga"] for m in recent)
    # simple tactical read from the numbers
    notes = []
    if style.get("possession_proxy", 0.5) > 0.52:
        notes.append("控球占优，习惯通过中场组织推进")
    elif style.get("possession_proxy", 0.5) < 0.46:
        notes.append("控球率偏低，更依赖转换进攻与定位球")
    if style.get("shots_pg", 0) > 14:
        notes.append("进攻端射门产量高，需要限制其禁区前沿的起脚")
    if style.get("sot_against_pg", 0) > 4.5:
        notes.append("防守端被射正较多，肋部与禁区保护存在漏洞")
    if last5["xg_against"] > last5["xg_for"]:
        notes.append("近 5 场 xG 处于劣势，场面控制力下降")
    else:
        notes.append("近 5 场 xG 占优，创造机会能力较强")
    return {
        "team": team,
        "found": True,
        "season": season,
        "played": int(len(games)),
        "style": style,
        "league_avg": {k: round(v, 2) for k, v in _league_avg(data_store.team_style()).items()},
        "last5": last5,
        "weaknesses": weaknesses,
        "notes": notes,
        "overall": {
            "points": int(games["points"].sum()),
            "gf": int(games["gf"].sum()),
            "ga": int(games["ga"].sum()),
            "xg_for": round(float(games["xg_for"].sum()), 1),
            "xg_against": round(float(games["xg_against"].sum()), 1),
        },
        "all_matches": games[["date", "opponent", "home", "gf", "ga", "result", "matchweek"]].to_dict(orient="records"),
    }


def recent_form_heatmap(team: str) -> dict:
    """Per-match xG for/against for a small heatmap on the scouting page."""
    games = _team_matches(team)
    rows = []
    for _, r in games.iterrows():
        rows.append({
            "matchweek": r["matchweek"],
            "opponent": r["opponent"],
            "home": bool(r["home"]),
            "result": r["result"],
            "gf": int(r["gf"]), "ga": int(r["ga"]),
            "xg_for": round(float(r["xg_for"]), 2),
            "xg_against": round(float(r["xg_against"]), 2),
        })
    return {"team": team, "rows": rows}
