"""Download raw Premier League data used by the project.

Sources
-------
1. Fantasy Premier League public API (bootstrap-static, fixtures, element-summary)
   -> players, teams, gameweek history, multi-season history.
2. football-data.co.uk E0.csv (2021/22 .. current season)
   -> match results, half-time scores, shots, corners, cards, closing odds, xG (2026/27).

Run:  python scripts/download_data.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
HIST = os.path.join(RAW, "history")
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
FPL = "https://fantasy.premierleague.com/api"


def _current_season_start(today: "datetime.date | None" = None) -> int:
    """Season start year for the football-data code (August boundary)."""
    from datetime import date
    today = today or date.today()
    return today.year if today.month >= 8 else today.year - 1


def _season_codes() -> list[str]:
    """football-data season codes: 2122 = 2021/22 ... current season."""
    start = max(_current_season_start(), 2021)
    return [f"{str(y)[-2:]}{str(y + 1)[-2:]}" for y in range(2021, start + 1)]


SEASONS = _season_codes()
# Re-download every run by default so the scheduled update really refreshes the
# data. Set USE_CACHE=1 to reuse files that already exist (faster local runs).
FORCE = os.environ.get("USE_CACHE", "0") != "1"


def _get(url: str, timeout: int = 30, retries: int = 3) -> bytes:
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": UA, "Accept": "*/*"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"failed to download {url}: {last}")


def _save(path: str, data: bytes, min_size: int = 100) -> None:
    if not FORCE and os.path.exists(path) and os.path.getsize(path) >= min_size:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def download_fpl() -> None:
    os.makedirs(RAW, exist_ok=True)
    print("[1/4] FPL bootstrap + fixtures ...")
    _save(os.path.join(RAW, "fpl_bootstrap.json"), _get(f"{FPL}/bootstrap-static/"))
    _save(os.path.join(RAW, "fpl_fixtures.json"), _get(f"{FPL}/fixtures/"))
    boot = json.load(open(os.path.join(RAW, "fpl_bootstrap.json"), encoding="utf-8"))
    ids = [e["id"] for e in boot["elements"] if e["minutes"] > 0]
    print(f"      {len(boot['elements'])} players, {len(boot['teams'])} teams, "
          f"{len(ids)} players with minutes")

    print("[2/4] FPL element-summary (gameweek + past seasons) ...")
    os.makedirs(HIST, exist_ok=True)

    def fetch(pid: int):
        path = os.path.join(HIST, f"{pid}.json")
        if not FORCE and os.path.exists(path) and os.path.getsize(path) > 50:
            return True
        try:
            _save(path, _get(f"{FPL}/element-summary/{pid}/", timeout=25))
            return True
        except Exception as e:  # noqa: BLE001
            print(f"      warn: {pid} {e}")
            return False

    with ThreadPoolExecutor(max_workers=8) as ex:
        ok = sum(1 for r in ex.map(fetch, ids) if r)
    print(f"      history fetched: {ok}/{len(ids)}")


def download_matches() -> None:
    print("[3/4] football-data.co.uk match CSV ...")
    for code in SEASONS:
        path = os.path.join(RAW, f"E0_{code}.csv")
        if not FORCE and os.path.exists(path) and os.path.getsize(path) > 1000:
            print(f"      cached E0_{code}.csv")
            continue
        url = f"https://www.football-data.co.uk/mmz4281/{code}/E0.csv"
        try:
            _save(path, _get(url, timeout=40), min_size=1000)
            print(f"      downloaded E0_{code}.csv")
        except Exception as e:  # noqa: BLE001
            print(f"      warn: {code} {e}")


def main() -> None:
    download_fpl()
    download_matches()
    print("[4/4] done ->", RAW)


if __name__ == "__main__":
    sys.exit(main())
