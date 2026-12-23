"""Writes example proof and repair exports using the real pipeline."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.main import run_export  # noqa: E402
from app.schema.models import AuditRequest  # noqa: E402

for s in json.loads((ROOT / "examples" / "scenarios.json").read_text("utf-8")):
    out = run_export(AuditRequest(**s["request"]))
    d = ROOT / "examples" / "exports" / s["id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "audit-record.json").write_text(json.dumps(out.record, indent=2, ensure_ascii=False) + "\n", "utf-8")
    (d / "chart-table.html").write_text(out.html_table, "utf-8")
    (d / "description.md").write_text(out.description, "utf-8")
    (d / "source.csv").write_text(out.source_csv, "utf-8")
    (d / "counterexamples.csv").write_text(out.counterexamples_csv, "utf-8")
