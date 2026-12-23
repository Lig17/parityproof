"""Rebuild confirmed VisText bar-chart data, with percentages and scale units made explicit."""
from __future__ import annotations

import json
import re
import sys
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
from app.schema.models import Dataset  # noqa: E402
from app.schema.numbers import fmt  # noqa: E402
from benchmark.external_vistext import rebuild  # noqa: E402

DIR = ROOT / "benchmark" / "datasets" / "external" / "vistext"
PERCENT = re.compile(r"\b(percent\w*|share|proportion|rate|for each of the following|popular\w*|growth)\b", re.I)


def normalise(ds: Dataset, axis: str) -> Dataset:
    """VisText stores percentages as fractions and scale in the title. Restore displayed units."""
    vals = [F(p.value) for p in ds.points]
    raw = ds.model_dump()
    m = re.search(r"\(in ([^)]*)\)", ds.title)
    if all(-1 <= v <= 1 for v in vals) and any(v.denominator > 1 for v in vals) and PERCENT.search(f"{ds.title} {axis}"):
        raw["unit"] = "%"
        for p in raw["points"]:
            p["value"] = fmt(F(p["value"]) * 100)
    elif m:
        raw["unit"] = re.sub(r"\*+$", "", m[1])[:40].strip()
    return Dataset(**raw)


def load(split: str) -> list[dict]:
    rows = json.loads((DIR / f"data_{split}.json").read_text("utf-8"))
    out = []
    for r in rows:
        ds = rebuild(r)
        if ds is not None:
            axis = " ".join(map(str, r["L1_properties"])) if isinstance(r["L1_properties"], list) else r["L1_properties"]
            out.append({"id": r["caption_id"], "img": r["img_id"], "dataset": normalise(ds, axis), "caption": r["caption_L2L3"]})
    return out
