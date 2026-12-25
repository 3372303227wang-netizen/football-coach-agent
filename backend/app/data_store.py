"""In-process data access layer.

Loads the processed CSVs once and exposes them as pandas DataFrames. The
dataset is small (a few thousand rows), so everything lives in memory; a
re-download is done by scripts/download_data.py + build_data.py, not here.
"""
from __future__ import annotations

import os
from functools import lru_cache

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT, "data", "processed")
MODELS_DIR = os.path.join(ROOT, "models")
OUTPUT_DIR = os.path.join(ROOT, "outputs")

def _latest_season() -> str:
    """Newest season present in the processed matches (rolls over with the data)."""
    m = pd.read_csv(os.path.join(DATA_DIR, "matches.csv"), usecols=["season"])
    return str(m["season"].max())


CURRENT_SEASON = _latest_season()


def last_match_date() -> str:
    m = matches()
    cur = m[m["season"] == CURRENT_SEASON]
    return str(cur["date"].max().date())


@lru_cache(maxsize=1)
def players() -> pd.DataFrame:
    df = pd.read_csv(os.path.join(DATA_DIR, "players.csv"))
    df["name"] = df["name"].fillna(df["web_name"])
    df["news"] = df["news"].fillna("")
    df["age"] = df["age"].fillna(df["age"].median())
    return df


@lru_cache(maxsize=1)
def matches() -> pd.DataFrame:
    return pd.read_csv(os.path.join(DATA_DIR, "matches.csv"), parse_dates=["date"])


@lru_cache(maxsize=1)
def teams() -> pd.DataFrame:
    return pd.read_csv(os.path.join(DATA_DIR, "teams.csv"))


@lru_cache(maxsize=1)
def team_style() -> pd.DataFrame:
    return pd.read_csv(os.path.join(DATA_DIR, "team_style.csv"))


@lru_cache(maxsize=1)
def player_history() -> pd.DataFrame:
    df = pd.read_csv(os.path.join(DATA_DIR, "player_history.csv"))
    df["kickoff_time"] = pd.to_datetime(df["kickoff_time"], errors="coerce", utc=True)
    return df


@lru_cache(maxsize=1)
def player_seasons() -> pd.DataFrame:
    return pd.read_csv(os.path.join(DATA_DIR, "player_seasons.csv"))


def current_teams() -> list[str]:
    """Teams in the current Premier League season, ordered alphabetically."""
    cur = matches()[matches()["season"] == CURRENT_SEASON]
    return sorted(set(cur["home_team"]) | set(cur["away_team"]))


def team_short(name: str) -> str:
    cur = matches()[matches()["season"] == CURRENT_SEASON]
    if "team_short" in players().columns:
        row = players()[players()["team"] == name]
        if len(row):
            return str(row.iloc[0]["team_short"])
    return name[:3].upper()


@lru_cache(maxsize=1)
def _fpl_team_names() -> dict[int, str]:
    import json

    raw = os.path.join(ROOT, "data", "raw", "fpl_bootstrap.json")
    if not os.path.exists(raw):
        return {}
    with open(raw, encoding="utf-8") as fh:
        boot = json.load(fh)
    return {int(t["id"]): t["name"] for t in boot.get("teams", [])}


@lru_cache(maxsize=1)
def _upcoming_all() -> list[dict]:
    """Unfinished fixtures from the FPL fixture list (includes the next matchweek)."""
    import json

    raw = os.path.join(ROOT, "data", "raw", "fpl_fixtures.json")
    if not os.path.exists(raw):
        return []
    with open(raw, encoding="utf-8") as fh:
        fixtures = json.load(fh)
    names = _fpl_team_names()
    out = []
    for f in fixtures:
        if f.get("finished"):
            continue
        home = names.get(int(f["team_h"]))
        away = names.get(int(f["team_a"]))
        if not home or not away or home not in current_teams() or away not in current_teams():
            continue
        out.append({
            "match_id": int(f["id"]),
            "matchweek": int(f["event"]) if f.get("event") else None,
            "date": str(f.get("kickoff_time", ""))[:10],
            "home_team": home,
            "away_team": away,
        })
    out.sort(key=lambda r: (r["matchweek"] or 999, r["date"]))
    return out


def next_matchweek() -> int | None:
    cur = matches()[matches()["season"] == CURRENT_SEASON]
    played = int(cur["matchweek"].max())
    upcoming = [f["matchweek"] for f in _upcoming_all() if f["matchweek"] and f["matchweek"] > played]
    return min(upcoming) if upcoming else None


def upcoming_fixtures() -> list[dict]:
    mw = next_matchweek()
    if mw is None:
        return []
    return [f for f in _upcoming_all() if f["matchweek"] == mw]
