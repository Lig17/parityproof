"""Accessible and machine-readable exports. All user text is escaped."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, UTC
from html import escape

from ..config import APP_VERSION
from ..schema.models import AuditResponse, Dataset, RepairResponse, RobustRequest, RobustResponse
from ..solvers.audit import LIMITATIONS


def html_table(ds: Dataset) -> str:
    unit = f" ({escape(ds.unit)})" if ds.unit else ""
    rows = "\n".join(
        f'      <tr><th scope="row">{escape(p.name)}</th><td>{escape(p.value)}</td></tr>'
        for p in ds.points)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{escape(ds.title)}</title>
  <style>
    body {{ font: 1rem/1.5 system-ui, sans-serif; margin: 2rem; color: #1c2826; }}
    table {{ border-collapse: collapse; }}
    caption {{ text-align: left; font-weight: 600; padding-bottom: .5rem; }}
    th, td {{ border: 1px solid #6b7a77; padding: .4rem .8rem; text-align: left; }}
    td {{ text-align: right; font-variant-numeric: tabular-nums; }}
  </style>
</head>
<body>
  <main>
  <h1>{escape(ds.title)}</h1>
  <table>
    <caption>{escape(ds.title)}: value by {escape(ds.category_label.lower())}</caption>
    <thead>
      <tr><th scope="col">{escape(ds.category_label)}</th><th scope="col">Value{unit}</th></tr>
    </thead>
    <tbody>
{rows}
    </tbody>
  </table>
  </main>
</body>
</html>
"""


def _safe(cell: str) -> str:
    """Neutralise spreadsheet formula injection in text cells."""
    return "'" + cell if cell[:1] in "=+-@\t\r" else cell


def to_csv(header: list[str], rows: list[list[str]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([_safe(h) for h in header])
    w.writerows(rows)
    return buf.getvalue()


def source_csv(ds: Dataset) -> str:
    head = f"Value ({ds.unit})" if ds.unit else "Value"
    return to_csv([ds.category_label, head], [[_safe(p.name), p.value] for p in ds.points])


def witness_csv(audit: AuditResponse) -> str:
    rows = []
    for r in audit.results:
        if r.witness:
            for p, q in zip(audit.dataset.points, r.witness.values):
                rows.append([
                    r.task.id, _safe(r.question), _safe(p.name), p.value, q.value,
                    "yes" if p.name in r.witness.changed else "no"])
    return to_csv(["task", "question", "category", "original", "alternative", "changed"], rows)


def description(audit: AuditResponse, fix: RepairResponse | None) -> str:
    ds = audit.dataset
    rep = fix.proposed if fix else audit.representation
    u = f" {ds.unit}" if ds.unit else ""
    lines = [f"# {ds.title}", "", f"Chart type: {ds.chart_type}. Unit: {ds.unit or 'none'}.", ""]
    if rep.alt_text:
        lines += ["## Short description", "", rep.alt_text, ""]
    if rep.long_description:
        lines += ["## Long description", "", rep.long_description, ""]
    lines += ["## Data", "", *[f"- {p.name}: {p.value}{u}" for p in ds.points], ""]
    lines += ["## Task check", ""]
    for r in (fix.after if fix else audit.results):
        lines.append(f"- {r.question} {r.status}. Source answer: {r.original_answer.text}.")
    return "\n".join([*lines, "", "## Limitations", "", *[f"- {x}" for x in LIMITATIONS], ""])


def record(audit: AuditResponse, fix: RepairResponse | None) -> dict:
    return {
        "record_type": "parityproof.audit",
        "parityproof_version": APP_VERSION,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "solver": audit.solver,
        "parser": {"method": audit.parse.method, "language_model": audit.parse.model},
        "audit": audit.model_dump(mode="json"),
        "repair": fix.model_dump(mode="json") if fix else None,
        "limitations": LIMITATIONS,
    }


def digest(body: dict) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def robust_record(req: RobustRequest, res: RobustResponse) -> dict:
    """Everything needed to recheck each counterexample offline with scripts/verify_record.py."""
    body = {
        "kind": "parityproof-robust-record", "version": APP_VERSION,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "dataset": req.dataset.model_dump(mode="json"), "domain": req.domain.model_dump(mode="json"),
        "representation": req.representation.model_dump(mode="json"),
        "options": req.options.model_dump(mode="json"), "response": res.model_dump(mode="json")}
    return {**body, "sha256": digest(body)}
