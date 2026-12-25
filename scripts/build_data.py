"""Build processed datasets from raw downloads.

Outputs (data/processed/):
  matches.csv         one row per Premier League match, 2021/22 .. current
  teams.csv           team-level season aggregates (attack / defence / style)
  players.csv         player snapshots for the current season
  player_history.csv  per-gameweek rows for current season players
  player_seasons.csv  per-season career rows for current season players
  team_style.csv      per-team aggregated style metrics for current season

Run:  python scripts/build_data.py
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data", "processed")
os.makedirs(OUT, exist_ok=True)

# football-data short names -> canonical display names used everywhere
TEAM_ALIASES = {
    "Man United": "Man Utd",
    "Man Utd": "Man Utd",
    "Tottenham": "Spurs",
    "Spurs": "Spurs",
    "Nott'm Forest": "Nott'm Forest",
    "Nottm Forest": "Nott'm Forest",
    "Newcastle": "Newcastle",
    "Coventry": "Coventry City",
    "Hull": "Hull City",
    "Ipswich": "Ipswich Town",
    "Brighton": "Brighton",
    "Leeds": "Leeds",
    "Sunderland": "Sunderland",
    "Bournemouth": "Bournemouth",
    "Crystal Palace": "Crystal Palace",
    "West Ham": "West Ham",
    "Wolves": "Wolves",
    "Burnley": "Burnley",
    "Aston Villa": "Aston Villa",
    "Arsenal": "Arsenal",
    "Brentford": "Brentford",
    "Chelsea": "Chelsea",
    "Everton": "Everton",
    "Fulham": "Fulham",
    "Liverpool": "Liverpool",
    "Man City": "Man City",
    "Nott'm Forest": "Nott'm Forest",
}

FPL_NAME_TO_CANON = {
    "Man Utd": "Man Utd",
    "Spurs": "Spurs",
    "Nott'm Forest": "Nott'm Forest",
    "Coventry City": "Coventry City",
    "Hull City": "Hull City",
    "Ipswich Town": "Ipswich Town",
    "Brighton": "Brighton",
    "Bournemouth": "Bournemouth",
    "Crystal Palace": "Crystal Palace",
    "Leeds": "Leeds",
    "Sunderland": "Sunderland",
    "Newcastle": "Newcastle",
    "Aston Villa": "Aston Villa",
    "Man City": "Man City",
    "Arsenal": "Arsenal",
    "Brentford": "Brentford",
    "Chelsea": "Chelsea",
    "Everton": "Everton",
    "Fulham": "Fulham",
    "Liverpool": "Liverpool",
}

MIN_SEASON_START = 2021


def _season_start(today: pd.Timestamp | None = None) -> int:
    """Season start year; a season begins in August."""
    today = today or pd.Timestamp.today()
    return today.year if today.month >= 8 else today.year - 1


def season_label(start_year: int) -> str:
    return f"{start_year}/{str(start_year + 1)[-2:]}"


def current_season_label() -> str:
    """The season currently in progress (e.g. '2026/27')."""
    return season_label(max(_season_start(), MIN_SEASON_START))


def _season_codes() -> list[str]:
    start = max(_season_start(), MIN_SEASON_START)
    return [f"{str(y)[-2:]}{str(y + 1)[-2:]}" for y in range(MIN_SEASON_START, start + 1)]


SEASON_CODES = _season_codes()
SEASON_LABEL = {
    code: season_label(2000 + int(code[:2])) for code in SEASON_CODES
}


def canon_team(name: str) -> str:
    name = str(name).strip()
    if name in TEAM_ALIASES:
        return TEAM_ALIASES[name]
    return name


def parse_dates(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")


def build_matches() -> pd.DataFrame:
    frames = []
    for code in SEASON_CODES:
        path = os.path.join(RAW, f"E0_{code}.csv")
        if not os.path.exists(path):
            continue
        df = pd.read_csv(path, encoding="utf-8-sig")
        df = df[df["HomeTeam"].notna() & df["AwayTeam"].notna()].copy()
        out = pd.DataFrame(index=df.index)
        out["season"] = SEASON_LABEL[code]
        out["date"] = parse_dates(df["Date"])
        out["home_team"] = df["HomeTeam"].map(canon_team)
        out["away_team"] = df["AwayTeam"].map(canon_team)
        out["home_goals"] = pd.to_numeric(df.get("FTHG"), errors="coerce")
        out["away_goals"] = pd.to_numeric(df.get("FTAG"), errors="coerce")
        out["ht_home_goals"] = pd.to_numeric(df.get("HTHG"), errors="coerce")
        out["ht_away_goals"] = pd.to_numeric(df.get("HTAG"), errors="coerce")
        out["result"] = df.get("FTR")
        out["home_shots"] = pd.to_numeric(df.get("HS"), errors="coerce")
        out["away_shots"] = pd.to_numeric(df.get("AS"), errors="coerce")
        out["home_shots_on_target"] = pd.to_numeric(df.get("HST"), errors="coerce")
        out["away_shots_on_target"] = pd.to_numeric(df.get("AST"), errors="coerce")
        out["home_corners"] = pd.to_numeric(df.get("HC"), errors="coerce")
        out["away_corners"] = pd.to_numeric(df.get("AC"), errors="coerce")
        out["home_yellow"] = pd.to_numeric(df.get("HY"), errors="coerce")
        out["away_yellow"] = pd.to_numeric(df.get("AY"), errors="coerce")
        out["home_red"] = pd.to_numeric(df.get("HR"), errors="coerce")
        out["away_red"] = pd.to_numeric(df.get("AR"), errors="coerce")
        out["home_fouls"] = pd.to_numeric(df.get("HF"), errors="coerce")
        out["away_fouls"] = pd.to_numeric(df.get("AF"), errors="coerce")
        out["home_xg"] = pd.to_numeric(df.get("HxG"), errors="coerce")
        out["away_xg"] = pd.to_numeric(df.get("AxG"), errors="coerce")
        out["odds_home"] = pd.to_numeric(df.get("AvgH"), errors="coerce")
        out["odds_draw"] = pd.to_numeric(df.get("AvgD"), errors="coerce")
        out["odds_away"] = pd.to_numeric(df.get("AvgA"), errors="coerce")
        out["odds_over25"] = pd.to_numeric(df.get("Avg>2.5"), errors="coerce")
        out["odds_under25"] = pd.to_numeric(df.get("Avg<2.5"), errors="coerce")
        out["odds_ah"] = pd.to_numeric(df.get("AHh"), errors="coerce")
        out = out.dropna(subset=["home_team", "away_team", "home_goals", "away_goals"])
        out["result"] = np.where(
            out["home_goals"] > out["away_goals"], "H",
            np.where(out["home_goals"] < out["away_goals"], "A", "D"))
        frames.append(out)
    matches = pd.concat(frames, ignore_index=True)
    matches = matches.sort_values(["date", "home_team"]).reset_index(drop=True)
    matches.insert(0, "match_id", range(1, len(matches) + 1))
    # closing implied probabilities (normalised)
    for side in ("home", "draw", "away"):
        matches[f"implied_{side}"] = 1.0 / matches[f"odds_{side}"]
    total = matches["implied_home"] + matches["implied_draw"] + matches["implied_away"]
    for side in ("home", "draw", "away"):
        matches[f"implied_{side}"] = matches[f"implied_{side}"] / total
    matches["matchweek"] = matches.groupby("season").cumcount() // 10 + 1
    matches.to_csv(os.path.join(OUT, "matches.csv"), index=False)
    print(f"matches.csv: {len(matches)} rows, seasons {matches['season'].nunique()}")
    return matches


def build_team_seasons(matches: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for season, df in matches.groupby("season"):
        for team, g in df.groupby("home_team"):
            home = g
            away = df[df["away_team"] == team]
            played = len(home) + len(away)
            if played == 0:
                continue
            gf = home["home_goals"].sum() + away["away_goals"].sum()
            ga = home["away_goals"].sum() + away["home_goals"].sum()
            wins = ((home["home_goals"] > home["away_goals"]).sum()
                    + (away["away_goals"] > away["home_goals"]).sum())
            draws = ((home["home_goals"] == home["away_goals"]).sum()
                     + (away["away_goals"] == away["home_goals"]).sum())
            losses = played - wins - draws
            pts = wins * 3 + draws
            rows.append({
                "season": season,
                "team": team,
                "played": int(played),
                "wins": int(wins),
                "draws": int(draws),
                "losses": int(losses),
                "points": int(pts),
                "goals_for": float(gf),
                "goals_against": float(ga),
                "goal_diff": float(gf - ga),
                "xg_for": float(home["home_xg"].sum() + away["away_xg"].sum())
                if home["home_xg"].notna().any() else np.nan,
                "xg_against": float(home["away_xg"].sum() + away["home_xg"].sum())
                if home["away_xg"].notna().any() else np.nan,
                "shots_for": float(home["home_shots"].sum() + away["away_shots"].sum()),
                "shots_against": float(home["away_shots"].sum() + away["home_shots"].sum()),
                "sot_for": float(home["home_shots_on_target"].sum() + away["away_shots_on_target"].sum()),
                "sot_against": float(home["away_shots_on_target"].sum() + away["home_shots_on_target"].sum()),
                "corners_for": float(home["home_corners"].sum() + away["away_corners"].sum()),
                "corners_against": float(home["away_corners"].sum() + away["home_corners"].sum()),
                "yellow_for": float(home["home_yellow"].sum() + away["away_yellow"].sum()),
                "fouls_for": float(home["home_fouls"].sum() + away["away_fouls"].sum()),
                "fouls_against": float(home["away_fouls"].sum() + away["home_fouls"].sum()),
                "home_goals_for": float(home["home_goals"].sum()),
                "home_goals_against": float(home["home_away_goals"].sum()) if False else float(home["away_goals"].sum()),
                "away_goals_for": float(away["away_goals"].sum()),
                "away_goals_against": float(away["home_goals"].sum()),
            })
    teams = pd.DataFrame(rows)
    teams["goal_diff_pg"] = teams["goal_diff"] / teams["played"]
    teams["points_pg"] = teams["points"] / teams["played"]
    teams["xg_diff_pg"] = (teams["xg_for"] - teams["xg_against"]) / teams["played"]
    teams["gf_pg"] = teams["goals_for"] / teams["played"]
    teams["ga_pg"] = teams["goals_against"] / teams["played"]
    teams["shots_pg"] = teams["shots_for"] / teams["played"]
    teams["sot_pg"] = teams["sot_for"] / teams["played"]
    teams["corners_pg"] = teams["corners_for"] / teams["played"]
    teams["possession_proxy"] = teams["shots_for"] / (teams["shots_for"] + teams["shots_against"])
    teams["ppda_proxy"] = teams["fouls_for"] / teams["played"]
    teams["season_rank"] = teams.groupby("season")["points"].rank(ascending=False, method="min").astype(int)
    teams.to_csv(os.path.join(OUT, "teams.csv"), index=False)
    print(f"teams.csv: {len(teams)} rows")
    return teams


def build_players(current_season: str, as_of: pd.Timestamp | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    boot = json.load(open(os.path.join(RAW, "fpl_bootstrap.json"), encoding="utf-8"))
    teams = {t["id"]: t for t in boot["teams"]}
    positions = {t["id"]: t["singular_name_short"] for t in boot["element_types"]}

    hist_frames = []
    season_frames = []
    for el in boot["elements"]:
        pid = el["id"]
        hp = os.path.join(RAW, "history", f"{pid}.json")
        history = []
        past = []
        if os.path.exists(hp):
            try:
                d = json.load(open(hp, encoding="utf-8"))
                history = d.get("history", []) or []
                past = d.get("history_past", []) or []
            except Exception:  # noqa: BLE001
                pass
        for row in history:
            hist_frames.append({
                "element": pid,
                "fixture": row.get("fixture"),
                "round": row.get("round"),
                "opponent_team": row.get("opponent_team"),
                "was_home": bool(row.get("was_home")),
                "kickoff_time": row.get("kickoff_time"),
                "minutes": row.get("minutes", 0) or 0,
                "goals": row.get("goals_scored", 0) or 0,
                "assists": row.get("assists", 0) or 0,
                "clean_sheets": row.get("clean_sheets", 0) or 0,
                "goals_conceded": row.get("goals_conceded", 0) or 0,
                "saves": row.get("saves", 0) or 0,
                "bonus": row.get("bonus", 0) or 0,
                "bps": row.get("bps", 0) or 0,
                "yellow": row.get("yellow_cards", 0) or 0,
                "red": row.get("red_cards", 0) or 0,
                "xg": float(row.get("expected_goals") or 0),
                "xa": float(row.get("expected_assists") or 0),
                "xgi": float(row.get("expected_goal_involvements") or 0),
                "xgc": float(row.get("expected_goals_conceded") or 0),
                "tackles": row.get("tackles", 0) or 0,
                "recoveries": row.get("recoveries", 0) or 0,
                "dc": row.get("defensive_contribution", 0) or 0,
                "cbi": row.get("clearances_blocks_interceptions", 0) or 0,
                "threat": float(row.get("threat") or 0),
                "creativity": float(row.get("creativity") or 0),
                "influence": float(row.get("influence") or 0),
                "ict": float(row.get("ict_index") or 0),
                "total_points": row.get("total_points", 0) or 0,
                "team_h_score": row.get("team_h_score"),
                "team_a_score": row.get("team_a_score"),
            })
        for row in past:
            season_frames.append({
                "element": pid,
                "season": row.get("season_name"),
                "start_cost": row.get("start_cost"),
                "end_cost": row.get("end_cost"),
                "total_points": row.get("total_points", 0) or 0,
                "minutes": row.get("minutes", 0) or 0,
                "goals": row.get("goals_scored", 0) or 0,
                "assists": row.get("assists", 0) or 0,
                "clean_sheets": row.get("clean_sheets", 0) or 0,
                "goals_conceded": row.get("goals_conceded", 0) or 0,
                "saves": row.get("saves", 0) or 0,
                "bonus": row.get("bonus", 0) or 0,
                "bps": row.get("bps", 0) or 0,
                "yellow": row.get("yellow_cards", 0) or 0,
                "red": row.get("red_cards", 0) or 0,
                "xg": float(row.get("expected_goals") or 0),
                "xa": float(row.get("expected_assists") or 0),
                "xgi": float(row.get("expected_goal_involvements") or 0),
                "xgc": float(row.get("expected_goals_conceded") or 0),
                "tackles": row.get("tackles", 0) or 0,
                "recoveries": row.get("recoveries", 0) or 0,
                "dc": row.get("defensive_contribution", 0) or 0,
                "cbi": row.get("clearances_blocks_interceptions", 0) or 0,
                "starts": row.get("starts", 0) or 0,
            })

    players = []
    for el in boot["elements"]:
        team = teams.get(el["team"], {})
        age = None
        if el.get("birth_date"):
            try:
                bd = pd.to_datetime(el["birth_date"])
                ref = as_of or pd.Timestamp.today().normalize()
                age = round((ref - bd).days / 365.25, 1)
            except Exception:  # noqa: BLE001
                age = None
        mins = el.get("minutes", 0) or 0
        players.append({
            "player_id": el["id"],
            "name": f"{el.get('first_name','')} {el.get('second_name','')}".strip(),
            "web_name": el.get("web_name"),
            "team": FPL_NAME_TO_CANON.get(team.get("name"), team.get("name")),
            "team_id": el.get("team"),
            "team_short": team.get("short_name"),
            "position": positions.get(el["element_type"]),
            "position_id": el["element_type"],
            "age": age,
            "birth_date": el.get("birth_date"),
            "region": el.get("region"),
            "status": el.get("status"),
            "chance_of_playing": el.get("chance_of_playing_next_round"),
            "news": el.get("news") or "",
            "now_cost": (el.get("now_cost") or 0) / 10.0,
            "total_points": el.get("total_points", 0) or 0,
            "points_per_game": _num(el.get("points_per_game")),
            "form": _num(el.get("form")),
            "minutes": mins,
            "starts": el.get("starts", 0) or 0,
            "goals": el.get("goals_scored", 0) or 0,
            "assists": el.get("assists", 0) or 0,
            "clean_sheets": el.get("clean_sheets", 0) or 0,
            "goals_conceded": el.get("goals_conceded", 0) or 0,
            "saves": el.get("saves", 0) or 0,
            "bonus": el.get("bonus", 0) or 0,
            "bps": el.get("bps", 0) or 0,
            "yellow": el.get("yellow_cards", 0) or 0,
            "red": el.get("red_cards", 0) or 0,
            "xg": _num(el.get("expected_goals")),
            "xa": _num(el.get("expected_assists")),
            "xgi": _num(el.get("expected_goal_involvements")),
            "xgc": _num(el.get("expected_goals_conceded")),
            "tackles": el.get("tackles", 0) or 0,
            "recoveries": el.get("recoveries", 0) or 0,
            "dc": el.get("defensive_contribution", 0) or 0,
            "cbi": el.get("clearances_blocks_interceptions", 0) or 0,
            "threat": _num(el.get("threat")),
            "creativity": _num(el.get("creativity")),
            "influence": _num(el.get("influence")),
            "ict": _num(el.get("ict_index")),
            "selected_by": _num(el.get("selected_by_percent")),
            "ep_next": _num(el.get("ep_next")),
            "value_form": _num(el.get("value_form")),
            "value_season": _num(el.get("value_season")),
            "season": current_season,
        })
    pdf = pd.DataFrame(players)
    # per-90 rates
    nineties = pdf["minutes"].clip(lower=1) / 90.0
    for col in ["goals", "assists", "xg", "xa", "xgi", "shots" if "shots" in pdf else "threat",
                "tackles", "recoveries", "dc", "saves", "bonus", "bps", "total_points"]:
        if col in pdf:
            pdf[f"{col}_p90"] = (pdf[col] / nineties).round(3)
    pdf.to_csv(os.path.join(OUT, "players.csv"), index=False)
    hist_df = pd.DataFrame(hist_frames)
    if len(hist_df):
        hist_df.to_csv(os.path.join(OUT, "player_history.csv"), index=False)
    seasons_df = pd.DataFrame(season_frames)
    if len(seasons_df):
        seasons_df.to_csv(os.path.join(OUT, "player_seasons.csv"), index=False)
    print(f"players.csv: {len(pdf)} rows | player_history: {len(hist_df)} | player_seasons: {len(seasons_df)}")
    return pdf, hist_df, seasons_df


def _num(v, default=0.0) -> float:
    try:
        if v is None or v == "":
            return default
        return float(v)
    except Exception:  # noqa: BLE001
        return default


def build_team_style(matches: pd.DataFrame, teams: pd.DataFrame, season: str) -> pd.DataFrame:
    cur = matches[matches["season"] == season]
    rows = []
    for team, g in cur.groupby("home_team"):
        home = g
        away = cur[cur["away_team"] == team]
        all_m = pd.concat([
            home.assign(_gf=home["home_goals"], _ga=home["away_goals"],
                        _sf=home["home_shots"], _sa=home["away_shots"],
                        _cor=home["home_corners"], _opp_cor=home["away_corners"],
                        _sotf=home["home_shots_on_target"], _sota=home["away_shots_on_target"]),
            away.assign(_gf=away["away_goals"], _ga=away["home_goals"],
                        _sf=away["away_shots"], _sa=away["home_shots"],
                        _cor=away["away_corners"], _opp_cor=away["home_corners"],
                        _sotf=away["away_shots_on_target"], _sota=away["home_shots_on_target"]),
        ])
        n = max(len(all_m), 1)
        shots = all_m["_sf"].sum()
        opp_shots = all_m["_sa"].sum()
        rows.append({
            "team": team,
            "season": season,
            "played": len(all_m),
            "goals_for_pg": all_m["_gf"].sum() / n,
            "goals_against_pg": all_m["_ga"].sum() / n,
            "shots_pg": shots / n,
            "shots_against_pg": opp_shots / n,
            "sot_pg": all_m["_sotf"].sum() / n,
            "sot_against_pg": all_m["_sota"].sum() / n,
            "corners_pg": all_m["_cor"].sum() / n,
            "corners_against_pg": all_m["_opp_cor"].sum() / n,
            "possession_proxy": shots / max(shots + opp_shots, 1),
            "conversion": all_m["_gf"].sum() / max(shots, 1),
            "defensive_rating": 1 - (all_m["_ga"].sum() / max(all_m["_sa"].sum(), 1)),
        })
    style = pd.DataFrame(rows)
    style.to_csv(os.path.join(OUT, "team_style.csv"), index=False)
    print(f"team_style.csv: {len(style)} rows")
    return style


def main() -> None:
    matches = build_matches()
    teams = build_team_seasons(matches)
    current = str(matches["season"].max())
    build_players(current, matches["date"].max())
    build_team_style(matches, teams, current)
    print("processed data written to", OUT)


if __name__ == "__main__":
    main()
