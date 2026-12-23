#!/usr/bin/env bash
# Verifies the dataset is reproducible, then evaluates it. Extra arguments go to run.py.
set -euo pipefail
cd "$(dirname "$0")/.."
.venv/bin/python benchmark/generator/generate.py --check
.venv/bin/python benchmark/run.py "$@"
