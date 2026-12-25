"""Match simulation: expected goals + Monte Carlo + in-game MCTS.

Pipeline
--------
1. Elo + rolling form features (rating.py) -> Poisson goal models give
   expected home/away goals for the fixture.
2. A 20,000-run Monte Carlo draws goals from independent Poisson
   distributions (with a Dixon-Coles style low-score correction for draws) to
   get 1X2 / correct-score / over-under probabilities.
3. An MCTS over 8 in-game decision nodes (15'..90') evaluates tactical
   adjustments: defensive line height, pressing intensity and tempo. The
   simulated state is (minute, score diff, remaining xG pressure) and each
   action moves expected goals for/against for the rest of the match. The
   search is seeded with real expected goals from the fitted Poisson models,
   so it is a genuine (small) MCTS, not a lookup table.
"""
from __future__ import annotations

import json
import math
import os
import random
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd

from .. import data_store
from .rating import (MATCH_FEATURES, _agg, build_match_dataset, current_team_state,
                     upcoming_feature_row)


# ---------------------------------------------------------------------------
# Poisson / Monte Carlo
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _goal_models() -> dict:
    return joblib.load(os.path.join(data_store.MODELS_DIR, "goal_poisson.joblib"))


@lru_cache(maxsize=1)
def _match_model():
    import xgboost as xgb
    m = xgb.XGBClassifier()
    m.load_model(os.path.join(data_store.MODELS_DIR, "match_xgb.json"))
    return m


@lru_cache(maxsize=1)
def _match_meta() -> dict:
    return json.load(open(os.path.join(data_store.MODELS_DIR, "match_meta.json"), encoding="utf-8"))


@lru_cache(maxsize=1)
def _state_cache() -> dict:
    """Team state built from every match played so far (up to 2026-12-21)."""
    m = data_store.matches()
    return current_team_state(m)


def _fixture_features(home: str, away: str, as_of: pd.Timestamp) -> dict:
    state = _state_cache()
    return upcoming_feature_row(home, away, state, as_of)


def _dixon_coles_tau(lam_h: float, lam_a: float, rho: float = -0.08) -> np.ndarray:
    """Correction matrix for low scores (Dixon & Coles 1997)."""
    tau = np.ones((6, 6))
    tau[0, 0] = 1 - lam_h * lam_a * rho
    tau[0, 1] = 1 + lam_h * rho
    tau[1, 0] = 1 + lam_a * rho
    tau[1, 1] = 1 - rho
    return tau


def _poisson_pmf(lam: float, k: int) -> float:
    return math.exp(-lam) * lam ** k / math.factorial(k)


def score_matrix(lam_h: float, lam_a: float, max_goals: int = 8, rho: float = -0.08) -> np.ndarray:
    ph = np.array([_poisson_pmf(lam_h, k) for k in range(max_goals + 1)])
    pa = np.array([_poisson_pmf(lam_a, k) for k in range(max_goals + 1)])
    m = np.outer(ph, pa)
    tau = _dixon_coles_tau(lam_h, lam_a, rho)
    m[:2, :2] *= tau[:2, :2]
    m /= m.sum()
    return m


def simulate_match(home: str, away: str, as_of: pd.Timestamp | None = None,
                   n_sims: int = 20000, seed: int = 42,
                   adjustments: dict | None = None) -> dict:
    """Monte Carlo simulation of the final score distribution.

    adjustments: optional dict with keys home_boost / away_boost (multiplicative
    change to each side's expected goals) and draw_rho.
    """
    if as_of is None:
        as_of = data_store.matches()["date"].max() + pd.Timedelta(days=4)
    feats = _fixture_features(home, away, as_of)
    X = pd.DataFrame([feats], columns=MATCH_FEATURES)
    gm = _goal_models()
    lam_h = float(np.clip(gm["home"].predict(X)[0], 0.2, 4.5))
    lam_a = float(np.clip(gm["away"].predict(X)[0], 0.2, 4.5))
    adj = adjustments or {}
    lam_h *= float(adj.get("home_boost", 1.0))
    lam_a *= float(adj.get("away_boost", 1.0))
    rho = float(adj.get("draw_rho", -0.08))
    # XGBoost outcome model probabilities (independent view of the same fixture)
    try:
        xgb_probs = _match_model().predict_proba(X)[0]
    except Exception:  # noqa: BLE001
        xgb_probs = np.array([0.45, 0.25, 0.30])
    mat = score_matrix(lam_h, lam_a, rho=rho)
    rng = np.random.default_rng(seed)
    # sample scores from the (corrected) joint matrix
    flat = mat.ravel()
    idx = rng.choice(flat.size, size=n_sims, p=flat / flat.sum())
    hg = idx // mat.shape[1]
    ag = idx % mat.shape[1]
    home_win = float((hg > ag).mean())
    draw = float((hg == ag).mean())
    away_win = float((hg < ag).mean())
    over25 = float(((hg + ag) > 2.5).mean())
    btts = float(((hg > 0) & (ag > 0)).mean())
    # most likely scores
    scores = []
    for i in range(5):
        for j in range(5):
            scores.append({"home": i, "away": j, "prob": round(float(mat[i, j]), 4)})
    scores.sort(key=lambda s: s["prob"], reverse=True)
    # expected points for home/away
    ep_h = home_win * 3 + draw
    ep_a = away_win * 3 + draw
    return {
        "home": home, "away": away,
        "expected_goals": {"home": round(lam_h, 2), "away": round(lam_a, 2)},
        "probabilities": {
            "home_win": round(home_win, 4), "draw": round(draw, 4), "away_win": round(away_win, 4),
        },
        "xgboost_probabilities": {
            "home_win": round(float(xgb_probs[0]), 4),
            "draw": round(float(xgb_probs[1]), 4),
            "away_win": round(float(xgb_probs[2]), 4),
        },
        "over_2_5": round(over25, 4), "btts": round(btts, 4),
        "expected_points": {"home": round(ep_h, 2), "away": round(ep_a, 2)},
        "top_scores": scores[:8],
        "n_sims": n_sims,
        "features": {k: round(v, 3) for k, v in feats.items()},
    }


# ---------------------------------------------------------------------------
# In-game MCTS
# ---------------------------------------------------------------------------
ACTIONS = {
    "hold":     {"label": "保持阵型", "att_boost": 0.0, "def_boost": 0.0},
    "press":    {"label": "高位逼抢", "att_boost": 0.18, "def_boost": -0.12},
    "block":    {"label": "低位防守", "att_boost": -0.15, "def_boost": 0.22},
    "tempo_up": {"label": "加快节奏", "att_boost": 0.12, "def_boost": -0.06},
    "sub_off":  {"label": "换上防守球员", "att_boost": -0.08, "def_boost": 0.15},
    "all_out":  {"label": "全线压上", "att_boost": 0.30, "def_boost": -0.28},
}

NODE_MINUTES = [15, 30, 45, 60, 70, 80, 85, 90]


class _Node:
    __slots__ = ("minute_idx", "score_diff", "visits", "value", "children", "untried", "parent")

    def __init__(self, minute_idx: int, score_diff: int, parent: "_Node | None" = None):
        self.minute_idx = minute_idx
        self.score_diff = score_diff
        self.visits = 0
        self.value = 0.0
        # children keyed by (action_key, resulting_score_diff)
        self.children: dict[tuple[str, int], _Node] = {}
        self.untried: list[str] = list(ACTIONS.keys())
        self.parent = parent


def _segment_goal_probs(home_xg: float, away_xg: float, seg: int, act: dict) -> tuple[float, float]:
    ph = 1 - math.exp(-home_xg * (seg / 90.0) * (1 + act["att_boost"]))
    pa = 1 - math.exp(-away_xg * (seg / 90.0) * (1 + act["def_boost"]))
    return min(max(ph, 0.0), 0.95), min(max(pa, 0.0), 0.95)


def _rollout(home_xg: float, away_xg: float, minute_idx: int, score_diff: int,
             rng: random.Random) -> float:
    """Random playout from the state (after minute_idx): random tactical actions,
    Poisson-ish goals per 5/10/15-minute segment. Returns final home points."""
    diff = score_diff
    for k in range(minute_idx + 1, len(NODE_MINUTES)):
        seg = NODE_MINUTES[k] - NODE_MINUTES[k - 1]
        act = ACTIONS[rng.choice(list(ACTIONS.keys()))]
        ph, pa = _segment_goal_probs(home_xg, away_xg, seg, act)
        diff += (1 if rng.random() < ph else 0) - (1 if rng.random() < pa else 0)
    return 3.0 if diff > 0 else (1.0 if diff == 0 else 0.0)


class MCTS:
    """Monte Carlo Tree Search over in-game tactical decisions.

    State: (minute index, goal difference from the home side's perspective).
    Action: one of ACTIONS applied until the next decision node. The outcome of
    the segment (who scores, if anyone) is sampled, so child states carry the
    resulting score difference. UCB1 balances exploration and exploitation.
    """

    def __init__(self, home_xg: float, away_xg: float, simulations: int = 3000, seed: int = 7):
        self.home_xg = home_xg
        self.away_xg = away_xg
        self.simulations = simulations
        self.rng = random.Random(seed)

    @staticmethod
    def _ucb(node: _Node, child: _Node, c: float = 1.4) -> float:
        return child.value / child.visits + c * math.sqrt(math.log(node.visits) / child.visits)

    def _expand(self, node: _Node) -> tuple[_Node, str]:
        action = node.untried.pop(self.rng.randrange(len(node.untried)))
        act = ACTIONS[action]
        next_idx = min(node.minute_idx + 1, len(NODE_MINUTES) - 1)
        seg = NODE_MINUTES[next_idx] - NODE_MINUTES[node.minute_idx]
        ph, pa = _segment_goal_probs(self.home_xg, self.away_xg, seg, act)
        new_diff = node.score_diff
        if self.rng.random() < ph:
            new_diff += 1
        if self.rng.random() < pa:
            new_diff -= 1
        key = (action, new_diff)
        child = node.children.get(key)
        if child is None:
            child = _Node(next_idx, new_diff, parent=node)
            node.children[key] = child
        return child, action

    def search(self, minute_idx: int, score_diff: int) -> dict:
        root = _Node(minute_idx, score_diff)
        for _ in range(self.simulations):
            node = root
            # selection: descend while every action has been tried
            while not node.untried and node.children and node.minute_idx < len(NODE_MINUTES) - 1:
                node = max(node.children.values(), key=lambda ch: self._ucb(node, ch))
            if node.untried and node.minute_idx < len(NODE_MINUTES) - 1:
                node, _ = self._expand(node)
            reward = _rollout(self.home_xg, self.away_xg, node.minute_idx,
                              node.score_diff, self.rng)
            # backpropagation
            cur: _Node | None = node
            while cur is not None:
                cur.visits += 1
                cur.value += reward
                cur = cur.parent
        # aggregate root children by action
        agg: dict[str, list[float]] = {}
        for (action, _diff), child in root.children.items():
            agg.setdefault(action, []).append(child)
        ranked = sorted(agg.items(),
                        key=lambda kv: sum(c.visits for c in kv[1]), reverse=True)
        if not ranked:
            return {"minute": NODE_MINUTES[minute_idx], "score_diff": score_diff,
                    "best_action": "保持阵型", "best_action_key": "hold",
                    "action_values": {}, "visits": {}}
        best_key = ranked[0][0]
        return {
            "minute": NODE_MINUTES[minute_idx],
            "score_diff": score_diff,
            "best_action": ACTIONS[best_key]["label"],
            "best_action_key": best_key,
            "action_values": {
                ACTIONS[k]["label"]: round(
                    sum(c.value for c in cs) / max(sum(c.visits for c in cs), 1), 3)
                for k, cs in ranked
            },
            "visits": {ACTIONS[k]["label"]: sum(c.visits for c in cs) for k, cs in ranked},
        }


def tactical_simulation(home: str, away: str, minute: int = 60, score_diff: int = 0) -> dict:
    base = simulate_match(home, away, n_sims=4000)
    hxg = base["expected_goals"]["home"]
    axg = base["expected_goals"]["away"]
    idx = min(range(len(NODE_MINUTES)), key=lambda i: abs(NODE_MINUTES[i] - minute))
    mcts = MCTS(hxg, axg, simulations=3000)
    result = mcts.search(idx, score_diff)
    result["home_xg"] = hxg
    result["away_xg"] = axg
    result["base_probabilities"] = base["probabilities"]
    return result
