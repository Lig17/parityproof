"""The real-caption oracle against exhaustive enumeration, and the production solver on random claims."""
import random
import sys
from fractions import Fraction as F
from itertools import product
from pathlib import Path

import pytest

pytest.importorskip("scipy")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmark.real import oracle  # noqa: E402

N, HI = 3, 4
WORLDS = [tuple(map(F, w)) for w in product(range(HI + 1), repeat=N)]


def claim(r):
    i, j = r.sample(range(N), 2)
    kind, op, v = r.choice(["max", "min"]), r.choice(["<", "<=", ">", ">="]), r.randrange(HI + 1)
    return r.choice([
        ("top", kind, i), ("top", kind, i, j), ("tie", kind, i, j), ("rank", kind, 2, i), ("b", i, op, v), ("b", i, "=", v),
        ("cmp", i, r.choice(["<", "<=", ">", "=", ">="]), j), ("cnt", r.randrange(1, N + 1), op, v), ("cge", r.randrange(1, N + 1), op, v),
        ("seq", r.choice("<>"), *r.sample(range(N), N)), ("all", op, v), ("ap", i, v), ("pr", i, v, 1)])


@pytest.mark.parametrize("seed", range(6))
def test_oracle_matches_enumeration(seed):
    r, seen = random.Random(seed), set()
    for _ in range(60):
        x = r.choice(WORLDS)
        claims = [c for c in (claim(r) for _ in range(r.randrange(1, 9))) if oracle.true_for(c, x) or r.random() < 0.02]
        task = r.choice([("maximum",), ("minimum",), ("ordering", 0, 2), ("lookup", 1)])
        if all(oracle.true_for(c, x) for c in claims):
            answers = {str(oracle.respond(task, w)) for w in WORLDS if all(oracle.true_for(c, w) for c in claims)}
            want = "determined" if len(answers) == 1 else "ambiguous"
        else:
            want = "contradicted"
        got = oracle.label(claims, task, x, 0, HI, 1)
        assert got == want, (claims, task, x)
        seen.add(got)
    assert {"determined", "ambiguous"} <= seen


def test_unclear_and_false_claims():
    x = (F(3), F(2), F(1))
    assert oracle.label([("X",)], ("maximum",), x, 0, 4, 1) == "unclear"
    assert oracle.label([("X",), ("top", "max", 0)], ("maximum",), x, 0, 4, 1) == "determined"
    assert oracle.label([("XF",), ("top", "max", 0)], ("maximum",), x, 0, 4, 1) == "contradicted"
