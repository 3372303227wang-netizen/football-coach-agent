"""FastAPI application for the Football Coach Agent.

Run from the backend directory:
    ..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import data_store
from .services import lineup, opponent, players, potential, simulation
from .services.features import POSITION_LABELS

app = FastAPI(
    title="足球教练智能助教 Agent API",
    description="英超 2026/27 赛季数据驱动的赛前分析、阵容排布与战术模拟",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STYLE_KEYS = ["possession", "counter", "pressing", "balanced"]

# In-memory coach preferences (a single local coach profile).
_prefs: dict = {"style": "balanced", "team": "Arsenal"}


# ---------------------------------------------------------------------------
# meta
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health() -> dict:
    m = data_store.matches()
    return {
        "status": "ok",
        "season": data_store.CURRENT_SEASON,
        "matches_loaded": int(len(m)),
        "players_loaded": int(len(data_store.players())),
        "last_match_date": str(m[m["season"] == data_store.CURRENT_SEASON]["date"].max().date()),
    }


@app.get("/api/meta")
def meta() -> dict:
    cur = data_store.matches()
    cur = cur[cur["season"] == data_store.CURRENT_SEASON]
    teams = sorted(set(cur["home_team"]) | set(cur["away_team"]))
    return {
        "season": data_store.CURRENT_SEASON,
        "teams": teams,
        "formations": lineup.formation_names(),
        "styles": [{"key": k, "label": players.STYLE_LABELS[k]} for k in STYLE_KEYS],
        "positions": [{"key": k, "label": v} for k, v in POSITION_LABELS.items()],
        "matches_played": int(len(cur)),
        "max_matchweek": int(cur["matchweek"].max()),
        "prefs": _prefs,
    }


class PrefsIn(BaseModel):
    style: str = "balanced"
    team: str = "Arsenal"


@app.get("/api/prefs")
def get_prefs() -> dict:
    return _prefs


@app.put("/api/prefs")
def set_prefs(body: PrefsIn) -> dict:
    if body.style not in STYLE_KEYS:
        raise HTTPException(400, "未知的战术风格")
    if body.team not in data_store.current_teams():
        raise HTTPException(400, "未知的球队")
    _prefs.update({"style": body.style, "team": body.team})
    return _prefs


# ---------------------------------------------------------------------------
# dashboard
# ---------------------------------------------------------------------------
@app.get("/api/dashboard")
def dashboard(team: str = "Arsenal") -> dict:
    m = data_store.matches()
    cur = m[m["season"] == data_store.CURRENT_SEASON].copy()
    teams = sorted(set(cur["home_team"]) | set(cur["away_team"]))
    if team not in teams:
        raise HTTPException(404, f"球队不存在: {team}")
    # table
    rows = []
    for t in teams:
        home = cur[cur["home_team"] == t]
        away = cur[cur["away_team"] == t]
        gf = int(home["home_goals"].sum() + away["away_goals"].sum())
        ga = int(home["away_goals"].sum() + away["home_goals"].sum())
        wins = int((home["home_goals"] > home["away_goals"]).sum() + (away["away_goals"] > away["home_goals"]).sum())
        draws = int((home["home_goals"] == home["away_goals"]).sum() + (away["away_goals"] == away["home_goals"]).sum())
        losses = int(len(home) + len(away) - wins - draws)
        pts = wins * 3 + draws
        rows.append({"team": t, "played": int(len(home) + len(away)), "w": wins, "d": draws, "l": losses,
                     "gf": gf, "ga": ga, "gd": gf - ga, "pts": pts})
    rows.sort(key=lambda r: (-r["pts"], -r["gd"], -r["gf"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    my = next(r for r in rows if r["team"] == team)
    # next fixtures
    next_mw = data_store.next_matchweek()
    fixtures = data_store.upcoming_fixtures()
    # recent form for the selected team
    games = opponent._team_matches(team)
    last5 = opponent._last5_summary(games)
    heatmap = opponent.recent_form_heatmap(team)["rows"]
    # squad summary
    df = players.enriched_players()
    own = df[df["team"] == team]
    top = own.sort_values("potential_score", ascending=False).head(5)
    return {
        "team": team,
        "season": data_store.CURRENT_SEASON,
        "table": rows,
        "my_team": my,
        "next_matchweek": next_mw,
        "fixtures": fixtures,
        "last5": last5,
        "heatmap": heatmap,
        "squad": {
            "size": int(len(own)),
            "avg_age": round(float(own["age"].mean()), 1),
            "top_players": [
                {"player_id": int(r["player_id"]), "web_name": r["web_name"], "position": r["position"],
                 "position_label": POSITION_LABELS.get(r["position"], r["position"]),
                 "potential_score": float(r["potential_score"]), "now_cost": float(r["now_cost"])}
                for _, r in top.iterrows()
            ],
        },
        "league_top_scorers": [
            {"web_name": r["web_name"], "team": r["team"], "goals": int(r["goals"]), "assists": int(r["assists"])}
            for _, r in df.sort_values(["goals", "assists"], ascending=False).head(8).iterrows()
        ],
    }


@app.get("/api/teams/{team}/style")
def team_style(team: str) -> dict:
    st = data_store.team_style()
    row = st[st["team"] == team]
    if not len(row):
        raise HTTPException(404, "球队不存在")
    return opponent.analyze_opponent(team)


@app.get("/api/teams/{team}/heatmap")
def team_heatmap(team: str) -> dict:
    return opponent.recent_form_heatmap(team)


# ---------------------------------------------------------------------------
# opponent scouting
# ---------------------------------------------------------------------------
@app.get("/api/scout/{team}")
def scout(team: str) -> dict:
    data = opponent.analyze_opponent(team)
    if not data.get("found"):
        raise HTTPException(404, f"球队不存在: {team}")
    return data


# ---------------------------------------------------------------------------
# players / recruitment
# ---------------------------------------------------------------------------
@app.get("/api/players")
def list_players(
    team: str | None = None,
    position: str | None = None,
    min_minutes: int = Query(0, ge=0),
    sort: str = Query("potential", pattern="^(potential|points|goals|assists|price|age)$"),
    limit: int = Query(50, ge=1, le=800),
) -> dict:
    df = players.enriched_players()
    if team:
        df = df[df["team"] == team]
    if position:
        df = df[df["position"] == position]
    df = df[df["minutes"] >= min_minutes]
    sort_col = {"potential": "potential_score", "points": "total_points", "goals": "goals",
                "assists": "assists", "price": "now_cost", "age": "age"}[sort]
    df = df.sort_values(sort_col, ascending=(sort == "age")).head(limit)
    return {
        "total": int(len(df)),
        "players": [
            {
                "player_id": int(r["player_id"]), "name": r["name"], "web_name": r["web_name"],
                "team": r["team"], "team_short": r["team_short"], "position": r["position"],
                "position_label": POSITION_LABELS.get(r["position"], r["position"]),
                "age": float(r["age"]), "now_cost": float(r["now_cost"]),
                "total_points": float(r["total_points"]), "minutes": int(r["minutes"]),
                "goals": int(r["goals"]), "assists": int(r["assists"]),
                "xg": round(float(r["xg"]), 2), "xa": round(float(r["xa"]), 2),
                "predicted_points": float(r["predicted_points"]),
                "potential_score": float(r["potential_score"]), "status": r["status"],
            }
            for _, r in df.iterrows()
        ],
    }


@app.get("/api/players/{player_id}")
def player_detail(player_id: int) -> dict:
    prof = players.player_profile(player_id)
    if prof is None:
        raise HTTPException(404, "球员不存在")
    return prof


@app.get("/api/potential")
def potential_ranking(position: str | None = None, team: str | None = None,
                      min_minutes: int = 180, limit: int = 30) -> dict:
    df = players.enriched_players()
    df = df[df["minutes"] >= min_minutes]
    if position:
        df = df[df["position"] == position]
    if team:
        df = df[df["team"] == team]
    df = df.sort_values("potential_score", ascending=False).head(limit)
    return {
        "total": int(len(df)),
        "players": [
            {
                "player_id": int(r["player_id"]), "web_name": r["web_name"], "team": r["team"],
                "position": r["position"], "position_label": POSITION_LABELS.get(r["position"], r["position"]),
                "age": float(r["age"]), "now_cost": float(r["now_cost"]),
                "predicted_points": float(r["predicted_points"]),
                "potential_score": float(r["potential_score"]),
                "total_points": float(r["total_points"]), "status": r["status"],
            }
            for _, r in df.iterrows()
        ],
    }


@app.get("/api/recruit")
def recruit(
    team: str = "Arsenal",
    style: str = "balanced",
    position: str | None = None,
    budget: float | None = None,
    max_age: int | None = None,
    limit: int = 20,
) -> dict:
    if team not in data_store.current_teams():
        raise HTTPException(404, f"球队不存在: {team}")
    cands = players.recruit_candidates(team, style=style, position=position, budget=budget,
                                       max_age=max_age, limit=limit)
    return {"team": team, "style": style, "needs": players.team_needs(team), "candidates": cands}


# ---------------------------------------------------------------------------
# lineup
# ---------------------------------------------------------------------------
class LineupIn(BaseModel):
    team: str
    formation: str = "4-3-3"
    style: str = "balanced"
    player_ids: list[int | None] | None = None


@app.post("/api/lineup/auto")
def lineup_auto(body: LineupIn) -> dict:
    if body.team not in data_store.current_teams():
        raise HTTPException(404, f"球队不存在: {body.team}")
    if body.formation not in lineup.FORMATIONS:
        raise HTTPException(400, f"未知阵型: {body.formation}")
    res = lineup.auto_lineup(body.team, body.formation, body.style)
    ids = [p["player"]["player_id"] if p["player"] else None for p in res["players"]]
    res["bench"] = lineup.bench_and_alternatives(body.team, body.formation, ids, body.style)["bench"]
    return res


@app.post("/api/lineup/evaluate")
def lineup_eval(body: LineupIn) -> dict:
    if body.formation not in lineup.FORMATIONS:
        raise HTTPException(400, f"未知阵型: {body.formation}")
    ids = body.player_ids or [None] * len(lineup.FORMATIONS[body.formation])
    res = lineup.evaluate_lineup(body.team, body.formation, ids, body.style)
    res["bench"] = lineup.bench_and_alternatives(body.team, body.formation, ids, body.style)["bench"]
    return res


# ---------------------------------------------------------------------------
# match simulation
# ---------------------------------------------------------------------------
class SimIn(BaseModel):
    home: str
    away: str
    n_sims: int = Field(10000, ge=1000, le=50000)
    home_boost: float = Field(1.0, ge=0.5, le=1.8)
    away_boost: float = Field(1.0, ge=0.5, le=1.8)
    draw_rho: float = Field(-0.08, ge=-0.3, le=0.1)


@app.post("/api/simulate")
def simulate(body: SimIn) -> dict:
    teams = data_store.current_teams()
    for t in (body.home, body.away):
        if t not in teams:
            raise HTTPException(404, f"球队不存在: {t}")
    return simulation.simulate_match(body.home, body.away, n_sims=body.n_sims,
                                     adjustments={"home_boost": body.home_boost,
                                                  "away_boost": body.away_boost,
                                                  "draw_rho": body.draw_rho})


class TacticalIn(BaseModel):
    home: str
    away: str
    minute: int = Field(60, ge=15, le=90)
    score_diff: int = Field(0, ge=-5, le=5)


@app.post("/api/tactical")
def tactical(body: TacticalIn) -> dict:
    teams = data_store.current_teams()
    for t in (body.home, body.away):
        if t not in teams:
            raise HTTPException(404, f"球队不存在: {t}")
    return simulation.tactical_simulation(body.home, body.away, minute=body.minute,
                                          score_diff=body.score_diff)


# ---------------------------------------------------------------------------
# fixtures of the upcoming matchweek with predictions
# ---------------------------------------------------------------------------
@app.get("/api/fixtures/predictions")
def fixture_predictions() -> dict:
    next_mw = data_store.next_matchweek()
    fx = data_store.upcoming_fixtures()
    out = []
    for r in fx:
        sim = simulation.simulate_match(r["home_team"], r["away_team"], n_sims=3000, seed=42)
        out.append({
            "match_id": int(r["match_id"]), "matchweek": next_mw,
            "date": r["date"], "home": r["home_team"], "away": r["away_team"],
            "expected_goals": sim["expected_goals"],
            "probabilities": sim["probabilities"],
        })
    return {"matchweek": next_mw, "fixtures": out}


# ---------------------------------------------------------------------------
# tactical report (PDF)
# ---------------------------------------------------------------------------
class ReportIn(BaseModel):
    team: str
    opponent: str
    formation: str = "4-3-3"
    style: str = "balanced"


@app.post("/api/report")
def build_report(body: ReportIn) -> dict:
    """Generate a PDF tactical handbook and return its path + download URL."""
    from .report import build_tactical_report

    teams = data_store.current_teams()
    for t in (body.team, body.opponent):
        if t not in teams:
            raise HTTPException(404, f"球队不存在: {t}")
    path = build_tactical_report(body.team, body.opponent, body.formation, body.style)
    name = os.path.basename(path)
    return {"file": name, "url": f"/api/report/{name}", "created": datetime.now().isoformat()}


@app.get("/api/report/{name}")
def download_report(name: str):
    from fastapi.responses import FileResponse

    path = os.path.join(data_store.OUTPUT_DIR, os.path.basename(name))
    if not os.path.exists(path):
        raise HTTPException(404, "报告不存在")
    return FileResponse(path, media_type="application/pdf", filename=name)


@app.get("/api/reports")
def list_reports() -> dict:
    if not os.path.isdir(data_store.OUTPUT_DIR):
        return {"reports": []}
    files = []
    for f in sorted(os.listdir(data_store.OUTPUT_DIR), reverse=True):
        if f.endswith(".pdf"):
            full = os.path.join(data_store.OUTPUT_DIR, f)
            files.append({"file": f, "size": os.path.getsize(full),
                          "created": datetime.fromtimestamp(os.path.getmtime(full)).isoformat(),
                          "url": f"/api/report/{f}"})
    return {"reports": files}


# ---------------------------------------------------------------------------
# serve the built frontend (optional, single-origin deployment)
# ---------------------------------------------------------------------------
_FRONTEND_DIST = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))
if os.path.isdir(_FRONTEND_DIST):
    import mimetypes

    from fastapi.staticfiles import StaticFiles

    # Windows registry can map .js to text/plain; force correct MIME types.
    mimetypes.add_type("application/javascript", ".js")
    mimetypes.add_type("text/css", ".css")
    mimetypes.add_type("image/svg+xml", ".svg")
    mimetypes.add_type("application/json", ".json")
    mimetypes.add_type("font/woff2", ".woff2")

    app.mount("/", StaticFiles(directory=_FRONTEND_DIST, html=True), name="frontend")
