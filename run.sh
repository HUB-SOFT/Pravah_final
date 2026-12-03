#!/usr/bin/env bash
# Pravah — one-command setup and launch.
#   ./run.sh          install, create .env if missing, start
#   ./run.sh --seed   also reset the demo workspace (deletes existing data)
set -euo pipefail
cd "$(dirname "$0")"

PY=${PYTHON:-python3}

echo "==> Installing dependencies"
"$PY" -m pip install -q -r requirements.txt

if [ ! -f .env ]; then
  echo "==> Creating .env from .env.example (edit it to add platform credentials)"
  cp .env.example .env
fi

if [ "${1:-}" = "--seed" ]; then
  echo "==> Resetting the demo workspace"
  "$PY" -m app.seed
fi

echo "==> Starting Pravah on http://127.0.0.1:8000"
exec "$PY" run.py
