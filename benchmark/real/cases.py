"""Held-out cases: confirmed data, a declared domain, four seeded tasks each, and oracle labels."""
from __future__ import annotations

import random
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
from app.schema.models import Domain  # noqa: E402
from app.schema.numbers import fmt  # noqa: E402
from benchmark.real.annotations import CLAIMS, SAMPLE  # noqa: E402
from benchmark.real.oracle import label  # noqa: E402
from benchmark.vistext_data import load  # noqa: E402


def domain_for(ds) -> Domain:
    """0 to twice the largest value (percentages: 0 to 100), on the finest grid the data use."""
    vals = [F(p.value) for p in ds.points]
    places = 0
    while any((v * 10**places).denominator != 1 for v in vals):
        places += 1
    if ds.unit == "%" and max(vals) <= 100:
        top = F(100)
    else:
        top = F(1)
        while top < 2 * max(vals):
            top *= 10
        while top / 2 >= 2 * max(vals):
            top /= 2
        top = F(-(-top * 10**places // 1), 10**places)
    return Domain(minimum="0", maximum=fmt(top), step=fmt(F(1, 10**places)), unit=ds.unit)


def build(cid: str, ds, caption: str, sentences: dict, labels: bool = True) -> dict:
    """One case. The tasks depend only on the caption id and the number of categories."""
    rng = random.Random(f"tasks-{cid}")
    i, j = rng.sample(range(len(ds.names)), 2)
    k = rng.randrange(len(ds.names))
    x = [F(p.value) for p in ds.points]
    dom = domain_for(ds)
    tuples = [("maximum",), ("minimum",), ("ordering", i, j), ("lookup", k)]
    claims = [c for s in sentences.values() for c in s]
    return {
        "id": cid, "dataset": ds, "domain": dom, "caption": caption, "x": x, "claims": claims,
        "tasks": [{"type": "maximum"}, {"type": "minimum"},
                  {"type": "ordering", "left": ds.names[i], "right": ds.names[j]},
                  {"type": "lookup", "entity": ds.names[k]}],
        "labels": [label(claims, t, x, dom.minimum, dom.maximum, dom.step) for t in tuples] if labels else None}


def cases(labels: bool = True) -> list[dict]:
    rows = {r["id"]: r for r in load("test")}
    return [build(cid, rows[cid]["dataset"], rows[cid]["caption"], CLAIMS[cid], labels) for cid in SAMPLE]
