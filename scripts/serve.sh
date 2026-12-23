#!/usr/bin/env bash
# Serves the API and the built frontend on http://127.0.0.1:8000
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f .env ]; then set -a; . ./.env; set +a; fi
exec .venv/bin/python -m uvicorn app.main:app --app-dir backend --port "${PARITYPROOF_PORT:-8000}"
