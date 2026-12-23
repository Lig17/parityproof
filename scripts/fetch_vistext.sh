#!/usr/bin/env bash
# Downloads VisText tabular data (GPL-3.0, ~11 MB) for local evaluation. Not redistributed.
set -euo pipefail
dir="$(cd "$(dirname "$0")/.." && pwd)/benchmark/datasets/external/vistext"
mkdir -p "$dir"
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
curl -fsSL --max-time 300 -o "$tmp" https://vis.csail.mit.edu/vistext/tabular.zip
unzip -o -j "$tmp" data_test.json data_validation.json -d "$dir"
