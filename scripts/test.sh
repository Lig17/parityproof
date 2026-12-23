#!/usr/bin/env bash
# Runs independent suites side by side, then the browser tests.
set -euo pipefail
cd "$(dirname "$0")/.."
(cd backend && ../.venv/bin/ruff check . && ../.venv/bin/python -m pytest -q) & a=$!
(cd frontend && npm run lint && npm run build && npm test) & b=$!
wait $a; wait $b
(cd frontend && npm run e2e)
