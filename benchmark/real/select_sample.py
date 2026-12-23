"""Freeze the reader, then draw the held-out sample. Refuses to run twice."""
from __future__ import annotations

import hashlib
import json
import random
import sys
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]
from benchmark.vistext_data import load  # noqa: E402

SEED, SIZE = 20261223, 110
SEEN = """3008_02 971_01 7444_01 5306_01 1439_02 4289_02 76_01 6252_01 512_02 6474_02 3572_01 512_01 1515_01
1170_01 4982_03 5209_01 2609_02 4227_01 421_02 1947_01 4230_02 706_02""".split()
FROZEN = [f"backend/app/{p}" for p in (
    "parsing/readings.py", "parsing/quantities.py", "parsing/offline.py", "solvers/robust.py",
    "parsing/llm_readings.py", "parsing/llm.py", "constraints/encoder.py", "validation/evaluator.py")] + [
    "benchmark/vistext_data.py"]


def hashes() -> dict:
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in FROZEN}


def main():
    out = Path(__file__).with_name("sample.json")
    if out.exists():
        sys.exit("sample.json exists. The sample is drawn once.")
    rows = load("test")
    seen_images = {r["img"] for r in rows if r["id"] in SEEN}
    dev_images = {r["img"] for r in load("validation")}
    pool: dict = {}
    rng = random.Random(SEED)
    for r in sorted(rows, key=lambda r: r["id"]):
        if r["img"] not in seen_images | dev_images:
            pool.setdefault(r["img"], []).append(r["id"])
    ids = [rng.choice(pool[i]) for i in rng.sample(sorted(pool), SIZE)]
    out.write_text(json.dumps({
        "drawn": datetime.now(UTC).isoformat(timespec="seconds"), "seed": SEED, "source": "VisText test split",
        "charts_available": len(pool), "excluded_seen_captions": SEEN, "ids": ids,
        "frozen_sha256": hashes()}, indent=1) + "\n", "utf-8")
    print(len(pool), "charts,", len(ids), "sampled")


if __name__ == "__main__":
    main()
