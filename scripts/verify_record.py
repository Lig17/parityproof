#!/usr/bin/env python3
"""Recheck every counterexample in a downloaded record. Uses no solver.

Usage: .venv/bin/python scripts/verify_record.py record.json
The checksum detects accidental edits only; it is not a signature.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.api.export import digest  # noqa: E402
from app.schema.models import Dataset, Domain, Options, RobustResponse  # noqa: E402
from app.validation.evaluator import holds  # noqa: E402
from app.witnesses.verifier import verify_witness  # noqa: E402


def check(record: dict) -> list[str]:
    body = {k: v for k, v in record.items() if k != "sha256"}
    problems = [] if digest(body) == record.get("sha256") else ["the checksum does not match"]
    ds, dom = Dataset(**record["dataset"]), Domain(**record["domain"])
    tol = Options(**record["options"]).tolerance
    res = RobustResponse(**record["response"])
    count = 0
    for task in res.results:
        for i in task.interpretations:
            where = f"{task.question} [{i.id}]"
            truthful = all(holds(c, ds.values()) for c in i.constraints)
            if i.result.status in ("DETERMINED", "AMBIGUOUS") and not truthful:
                problems.append(f"{where}: a constraint is false for the source data")
            if i.result.status == "CONTRADICTED" and truthful:
                problems.append(f"{where}: no constraint is false for the source data")
            if i.result.status == "AMBIGUOUS":
                w = i.result.witness
                if w is None or not verify_witness(
                        ds, dom, i.constraints, task.task, w.values, tol, w.l1_distance).valid:
                    problems.append(f"{where}: the counterexample is not valid")
                count += 1
    print(f"{count} counterexamples rechecked, {len(problems)} problems")
    return problems


if __name__ == "__main__":
    found = check(json.loads(Path(sys.argv[1]).read_text("utf-8")))
    print("\n".join(found) or "Record is consistent. DETERMINED verdicts still rest on Z3.")
    sys.exit(bool(found))
