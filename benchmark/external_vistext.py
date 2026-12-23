"""External check on real human-written captions from VisText (Tang, Boggust and Satyanarayan, 2023).

VisText is GPL-3.0 and is NOT redistributed here; fetch it with scripts/fetch_vistext.sh. It has no
answerability labels, so this reports coverage and controls rather than accuracy:
  * caption coverage: how often the offline parser can interpret a real caption at all;
  * table control: a complete table built from the real data should determine maximum and minimum.
Only charts whose flattened table can be rebuilt without guessing are used.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

from pydantic import ValidationError  # noqa: E402

from app.api.datasets import suggest_domain  # noqa: E402
from app.parsing.offline import OfflineParser  # noqa: E402
from app.repair.engine import full_table  # noqa: E402
from app.schema.models import AuditRequest, Dataset, Representation  # noqa: E402
from app.solvers.audit import audit  # noqa: E402

SOURCE = ROOT / "benchmark" / "datasets" / "external" / "vistext" / "data_test.json"
OUT = ROOT / "benchmark" / "results" / "vistext.json"


def rebuild(row) -> Dataset | None:
    """Recover (category, value) pairs using the axis tick names as an unambiguous key."""
    props = row["L1_properties"]
    props = ast.literal_eval(props) if isinstance(props, str) else props
    if props[0] != "bar":
        return None
    title, body = row["datatable"].split(" <s> ", 1)
    ticks = {}
    for axis in ("xtick", "ytick"):
        m = re.search(rf"{axis} (.*?)(?= ytick | marks )", row["scenegraph"])
        ticks[axis] = re.findall(r"[xy] -?[\d.]+ val (.*?)(?= [xy] -?[\d.]+ val |$)", m[1]) if m else []
    numeric = [all(re.fullmatch(r"-?[\d,.]+", t) for t in v) for v in ticks.values()]
    if numeric[0] == numeric[1]:
        return None
    names = ticks["ytick" if numeric[0] else "xtick"]
    header = next((f"{a} {b} " for a, b in ((props[1 + 1], props[3]), (props[3], props[2])) if body.startswith(f"{a} {b} ")), None)
    if header is None or not 2 <= len(names) <= 30:
        return None
    body, points = body[len(header):] + " ", []
    value_first = bool(numeric[0])
    left = set(names)
    while body.strip():
        hit = None
        for n in sorted(left, key=len, reverse=True):
            pat = rf"(-?\d+(?:\.\d+)?) {re.escape(n)} " if value_first else rf"{re.escape(n)} (-?\d+(?:\.\d+)?) "
            if m := re.match(pat, body):
                hit = (n, m)
                break
        if hit is None:
            return None
        points.append({"name": hit[0], "value": hit[1][1]})
        left.discard(hit[0])
        body = body[hit[1].end():]
    if left:
        return None
    try:
        return Dataset(title=title[:200], chart_type="bar", points=points, provenance="json")
    except ValidationError:
        return None


def main():
    if not SOURCE.exists():
        sys.exit("VisText not found. Run scripts/fetch_vistext.sh first.")
    rows = json.loads(SOURCE.read_text("utf-8"))
    captions, control, sentences, reasons, contradictions = Counter(), Counter(), Counter(), Counter(), []
    used = 0
    for row in rows:
        ds = rebuild(row)
        if ds is None:
            continue
        used += 1
        base = {"dataset": ds, "domain": suggest_domain(ds)}
        tasks = [{"type": "maximum"}, {"type": "minimum"}]
        text = row["caption_L2L3"][:10_000]
        r = audit(AuditRequest(**base, representation={"alt_text": text}, tasks=tasks[:1]))
        captions[r.results[0].status] += 1
        parsed = r.parse
        total = len(OfflineParser(ds).sentences(text))
        sentences["total"] += total
        sentences["unresolved"] += len(parsed.unresolved)
        reasons.update(u.reason for u in parsed.unresolved)
        if r.results[0].status == "CONTRADICTED":
            contradictions.append({"caption_id": row["caption_id"], "statement": r.results[0].violated[0].span.text})
        t = audit(AuditRequest(**base, representation=Representation(table=full_table(ds)), tasks=tasks))
        control.update(x.status for x in t.results)
    out = {
        "source": "VisText test split (GPL-3.0, not redistributed)", "url": "https://github.com/mitvis/vistext",
        "captions_in_split": len(rows), "evaluated_captions": used,
        "selection": "bar charts whose flattened table is recovered exactly from axis tick names",
        "caption_status_for_maximum": captions, "sentences": sentences, "unresolved_reasons": reasons,
        "abstention_rate": round(captions["UNVERIFIED"] / used, 4) if used else None,
        "contradictions_reported": contradictions,
        "table_control": {"tasks": sum(control.values()), "statuses": control},
        "note": "VisText has no answerability labels, so no accuracy is reported."}
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", "utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
