#!/usr/bin/env bash
# Creates .venv, installs both halves and builds the frontend.
set -euo pipefail
cd "$(dirname "$0")/.."
"${PYTHON:-python3}" -m venv .venv
.venv/bin/pip install -q -r backend/requirements-dev.txt
(cd frontend && npm ci && npm run build)
