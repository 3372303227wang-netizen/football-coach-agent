#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  echo "[1/2] Creating virtual environment and installing dependencies..."
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
fi
echo "[2/2] Starting server ... open http://127.0.0.1:8000 in your browser"
cd backend
exec ../.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
