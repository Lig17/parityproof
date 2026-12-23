"""Cross-checks between the benchmark oracle, the saved dataset and the production system."""
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmark.ground_truth.enumerator import World, solve, valid_witness  # noqa: E402
from app.validation.evaluator import holds  # noqa: E402

from .test_solver import A, ALL_CONSTRAINTS, B, C, F  # noqa: E402

CASES = [json.loads(x) for x in (ROOT / "benchmark/datasets/paritybench.jsonl").read_text("utf-8").splitlines()]


def test_oracle_hand_computed():
    args = (["a", "b", "c"], [45, 35, 20], {"minimum": 0, "maximum": 50, "step": 5})
    cons = [{"type": "total", "value": 100}, {"type": "unique_extreme", "kind": "min", "entity": "c"}]
    assert solve(*args, cons, {"type": "maximum"}) == {"label": "ambiguous", "false": [], "min_l1": "10"}
    assert solve(*args, cons, {"type": "minimum"})["label"] == "answerable"
    assert solve(*args, [{"type": "total", "value": 90}], {"type": "maximum"})["label"] == "contradictory"
    assert valid_witness(*args, cons, {"type": "maximum"}, [40, 40, 20])
    assert not valid_witness(*args, cons, {"type": "maximum"}, [41, 39, 20])


def test_two_independent_evaluators_agree():
    w = World([A, B, C], [1, 2, 3], {"minimum": 0, "maximum": 3, "step": 1}, ["1.5", "5.5", 1])
    for c in ALL_CONSTRAINTS:
        got = w.sat(c.model_dump(exclude={"id", "span", "origin"}), w.X)
        for row, g in zip(w.X, got):
            assert g == holds(c, dict(zip((A, B, C), [F(int(v), w.scale) for v in row])))


def test_oracle_shares_no_code_with_the_app():
    src = (ROOT / "benchmark/ground_truth/enumerator.py").read_text()
    code = "\n".join(line for line in src.splitlines() if line.startswith(("import", "from")))
    assert "app" not in code and "z3" not in code


def test_dataset_shape_and_splits():
    assert len(CASES) == 500 and sum(c["split"] == "eval" for c in CASES) == 400
    key = lambda c: json.dumps([c["dataset"], c["task"], c["representation"]], sort_keys=True)  # noqa: E731
    assert len({key(c) for c in CASES}) == 500
    assert not any("held_out_paraphrase" in c["tags"] for c in CASES if c["split"] == "dev")


def test_saved_labels_are_reproducible():
    for c in random.Random(0).sample(CASES, 25):
        pts = c["dataset"]["points"]
        got = solve([p["name"] for p in pts], [p["value"] for p in pts], c["domain"], c["gold_constraints"], c["task"])
        assert (got["label"], got["min_l1"]) == (c["label"], c["min_l1"])


@pytest.mark.slow
def test_generator_is_deterministic():
    run = subprocess.run([sys.executable, str(ROOT / "benchmark/generator/generate.py"), "--check"], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout


def test_saved_results_match_dataset():
    import hashlib
    path = ROOT / "benchmark/results/summary.json"
    if not path.exists():
        pytest.skip("benchmark not run yet")
    s = json.loads(path.read_text("utf-8"))
    assert s["dataset_sha256"] == hashlib.sha256((ROOT / "benchmark/datasets/paritybench.jsonl").read_bytes()).hexdigest()
    assert s["evaluated_cases"] == 400
    for x in s["systems"]:
        assert ("metrics" in x) == x["evaluated"] and (x["evaluated"] or x["reason"])
