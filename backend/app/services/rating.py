"""Elo ratings + rolling team-form features for match prediction.

Every feature row for a historical match is computed from information available
*strictly before kick-off* (no leakage). The same functions build the feature row
for an upcoming fixture from the current team state.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

MATCH_FEATURES = [
    "elo_diff", "home_elo", "away_elo",
    "h_pts", "h_gf", "h_ga", "h_sf", "h_sa", "h_sotf", "h_sota", "h_cor", "h_xgf", "h_xga",
    "a_pts", "a_gf", "a_ga", "a_sf", "a_sa", "a_sotf", "a_sota", "a_cor", "a_xgf", "a_xga",
    "pts_diff", "gf_diff", "ga_diff", "sf_diff", "sotf_diff", "xgf_diff", "xga_diff",
    "h_home_pts", "a_away_pts", "h_rest", "a_rest", "h_played", "a_played",
]

LEAGUE_DEFAULTS = dict(pts=1.2, gf=1.4, ga=1.4, sf=12.0, sa=12.0, sotf=4.2, sota=4.2,
                       cor=5.0, xgf=1.4, xga=1.4)


def _num(v: Any, default: float = 0.0) -> float:
    try:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return default
        return float(v)
    except Exception:  # noqa: BLE001
        return default


def _agg(games: list[dict], last: int = 5) -> dict:
    g = games[-last:]
    if not g:
        return {**LEAGUE_DEFAULTS, "n": 0}
    n = len(g)
    return {
        "pts": sum(x["pts"] for x in g) / n,
        "gf": sum(x["gf"] for x in g) / n,
        "ga": sum(x["ga"] for x in g) / n,
        "sf": sum(x["sf"] for x in g) / n,
        "sa": sum(x["sa"] for x in g) / n,
        "sotf": sum(x["sotf"] for x in g) / n,
        "sota": sum(x["sota"] for x in g) / n,
        "cor": sum(x["cor"] for x in g) / n,
        "xgf": sum(x["xgf"] for x in g) / n,
        "xga": sum(x["xga"] for x in g) / n,
        "n": n,
    }


def _match_record(r: pd.Series, team: str, is_home: bool) -> dict:
    hs, as_ = int(r["home_goals"]), int(r["away_goals"])
    if is_home:
        gf, ga = hs, as_
        sf, sa = _num(r["home_shots"]), _num(r["away_shots"])
        sotf, sota = _num(r["home_shots_on_target"]), _num(r["away_shots_on_target"])
        cor, opp_cor = _num(r["home_corners"]), _num(r["away_corners"])
        xgf = _num(r["home_xg"], hs)
        xga = _num(r["away_xg"], as_)
    else:
        gf, ga = as_, hs
        sf, sa = _num(r["away_shots"]), _num(r["home_shots"])
        sotf, sota = _num(r["away_shots_on_target"]), _num(r["home_shots_on_target"])
        cor, opp_cor = _num(r["away_corners"]), _num(r["home_corners"])
        xgf = _num(r["away_xg"], as_)
        xga = _num(r["home_xg"], hs)
    pts = 3 if gf > ga else (1 if gf == ga else 0)
    return dict(
        team=team, date=r["date"], home=is_home, pts=pts, gf=gf, ga=ga,
        sf=sf, sa=sa, sotf=sotf, sota=sota, cor=cor, opp_cor=opp_cor,
        xgf=xgf, xga=xga, match_id=int(r.get("match_id", 0)),
        opponent=r["away_team"] if is_home else r["home_team"],
        home_goals=hs, away_goals=as_,
    )


def _elo_update(rating_h: float, rating_a: float, hs: int, as_: int,
                k: float = 22.0, home_adv: float = 60.0) -> tuple[float, float]:
    exp_h = 1.0 / (1.0 + 10 ** ((rating_a - (rating_h + home_adv)) / 400.0))
    score_h = 1.0 if hs > as_ else (0.5 if hs == as_ else 0.0)
    gd = abs(hs - as_)
    mult = 1.0 if gd <= 1 else (1.5 if gd == 2 else (1.75 if gd == 3 else 1.75 + (gd - 3) * 0.1))
    delta = k * mult * (score_h - exp_h)
    return rating_h + delta, rating_a - delta


def build_match_dataset(matches: pd.DataFrame) -> pd.DataFrame:
    """Return matches enriched with pre-match Elo/form features and post Elo."""
    matches = matches.sort_values(["date", "match_id"]).reset_index(drop=True)
    ratings: dict[str, float] = {}
    history: dict[str, list[dict]] = {}
    rows: list[dict] = []
    for _, r in matches.iterrows():
        h, a, date = r["home_team"], r["away_team"], r["date"]
        rh = ratings.get(h, 1500.0)
        ra = ratings.get(a, 1500.0)
        hh, aa = history.get(h, []), history.get(a, [])
        hf, af = _agg(hh), _agg(aa)
        h_home, a_away = _agg([x for x in hh if x["home"]]), _agg([x for x in aa if not x["home"]])
        rest_h = min((date - hh[-1]["date"]).days, 30) if hh else 14
        rest_a = min((date - aa[-1]["date"]).days, 30) if aa else 14
        row = {
            "match_id": r["match_id"], "season": r["season"], "date": date,
            "home_team": h, "away_team": a,
            "home_goals": int(r["home_goals"]), "away_goals": int(r["away_goals"]),
            "ht_home_goals": r.get("ht_home_goals"), "ht_away_goals": r.get("ht_away_goals"),
            "result": r["result"],
            "home_xg": r.get("home_xg"), "away_xg": r.get("away_xg"),
            "odds_home": r.get("odds_home"), "odds_draw": r.get("odds_draw"), "odds_away": r.get("odds_away"),
            "implied_home": r.get("implied_home"), "implied_draw": r.get("implied_draw"), "implied_away": r.get("implied_away"),
            "home_elo": rh, "away_elo": ra, "elo_diff": rh - ra,
            "h_pts": hf["pts"], "h_gf": hf["gf"], "h_ga": hf["ga"], "h_sf": hf["sf"], "h_sa": hf["sa"],
            "h_sotf": hf["sotf"], "h_sota": hf["sota"], "h_cor": hf["cor"], "h_xgf": hf["xgf"], "h_xga": hf["xga"],
            "a_pts": af["pts"], "a_gf": af["gf"], "a_ga": af["ga"], "a_sf": af["sf"], "a_sa": af["sa"],
            "a_sotf": af["sotf"], "a_sota": af["sota"], "a_cor": af["cor"], "a_xgf": af["xgf"], "a_xga": af["xga"],
            "h_home_pts": h_home["pts"], "a_away_pts": a_away["pts"],
            "h_rest": rest_h, "a_rest": rest_a, "h_played": len(hh), "a_played": len(aa),
        }
        row["pts_diff"] = row["h_pts"] - row["a_pts"]
        row["gf_diff"] = row["h_gf"] - row["a_gf"]
        row["ga_diff"] = row["h_ga"] - row["a_ga"]
        row["sf_diff"] = row["h_sf"] - row["a_sf"]
        row["sotf_diff"] = row["h_sotf"] - row["a_sotf"]
        row["xgf_diff"] = row["h_xgf"] - row["a_xgf"]
        row["xga_diff"] = row["h_xga"] - row["a_xga"]
        hs, as_ = int(r["home_goals"]), int(r["away_goals"])
        rh_post, ra_post = _elo_update(rh, ra, hs, as_)
        ratings[h], ratings[a] = rh_post, ra_post
        row["home_elo_post"] = rh_post
        row["away_elo_post"] = ra_post
        rows.append(row)
        history.setdefault(h, []).append(_match_record(r, h, True))
        history.setdefault(a, []).append(_match_record(r, a, False))
    return pd.DataFrame(rows)


def current_team_state(matches: pd.DataFrame, as_of: pd.Timestamp | None = None) -> dict[str, dict]:
    """Team state after the most recent match in `matches`."""
    matches = matches.sort_values(["date", "match_id"]).reset_index(drop=True)
    ratings: dict[str, float] = {}
    history: dict[str, list[dict]] = {}
    for _, r in matches.iterrows():
        h, a = r["home_team"], r["away_team"]
        rh, ra = ratings.get(h, 1500.0), ratings.get(a, 1500.0)
        rh_post, ra_post = _elo_update(rh, ra, int(r["home_goals"]), int(r["away_goals"]))
        ratings[h], ratings[a] = rh_post, ra_post
        history.setdefault(h, []).append(_match_record(r, h, True))
        history.setdefault(a, []).append(_match_record(r, a, False))
    if as_of is None:
        as_of = matches["date"].max() + pd.Timedelta(days=3)
    state: dict[str, dict] = {}
    for team in set(matches["home_team"]) | set(matches["away_team"]):
        games = history.get(team, [])
        form = _agg(games)
        home_form = _agg([x for x in games if x["home"]])
        away_form = _agg([x for x in games if not x["home"]])
        last = games[-1]["date"] if games else None
        state[team] = {
            "team": team, "elo": ratings.get(team, 1500.0), "form": form,
            "home_form": home_form, "away_form": away_form,
            "last_date": last, "played": len(games),
            "rest": min((as_of - last).days, 30) if last is not None else 14,
            "games": games,
        }
    return state


def upcoming_feature_row(home: str, away: str, state: dict[str, dict],
                         as_of: pd.Timestamp) -> dict:
    hs, as_ = state[home], state[away]
    hf, af = hs["form"], as_["form"]
    rest_h = min((as_of - hs["last_date"]).days, 30) if hs["last_date"] is not None else 14
    rest_a = min((as_of - as_["last_date"]).days, 30) if as_["last_date"] is not None else 14
    row = {
        "home_elo": hs["elo"], "away_elo": as_["elo"], "elo_diff": hs["elo"] - as_["elo"],
        "h_pts": hf["pts"], "h_gf": hf["gf"], "h_ga": hf["ga"], "h_sf": hf["sf"], "h_sa": hf["sa"],
        "h_sotf": hf["sotf"], "h_sota": hf["sota"], "h_cor": hf["cor"], "h_xgf": hf["xgf"], "h_xga": hf["xga"],
        "a_pts": af["pts"], "a_gf": af["gf"], "a_ga": af["ga"], "a_sf": af["sf"], "a_sa": af["sa"],
        "a_sotf": af["sotf"], "a_sota": af["sota"], "a_cor": af["cor"], "a_xgf": af["xgf"], "a_xga": af["xga"],
        "h_home_pts": hs["home_form"]["pts"], "a_away_pts": as_["away_form"]["pts"],
        "h_rest": rest_h, "a_rest": rest_a, "h_played": hs["played"], "a_played": as_["played"],
    }
    row["pts_diff"] = row["h_pts"] - row["a_pts"]
    row["gf_diff"] = row["h_gf"] - row["a_gf"]
    row["ga_diff"] = row["h_ga"] - row["a_ga"]
    row["sf_diff"] = row["h_sf"] - row["a_sf"]
    row["sotf_diff"] = row["h_sotf"] - row["a_sotf"]
    row["xgf_diff"] = row["h_xgf"] - row["a_xgf"]
    row["xga_diff"] = row["h_xga"] - row["a_xga"]
    return {k: float(row[k]) for k in MATCH_FEATURES}
