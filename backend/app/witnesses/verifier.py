"""Independent witness verification. Trusts nothing reported by the solver."""
from __future__ import annotations

from fractions import Fraction as F

from ..schema.models import Check, Dataset, Domain, Point, Verification
from ..schema.numbers import fmt
from ..validation.evaluator import answer, answers_differ, holds, in_domain


def l1(a: dict[str, F], b: dict[str, F]) -> F:
    return sum((abs(a[k] - b[k]) for k in a), F(0))


def verify_witness(
    dataset: Dataset,
    domain: Domain,
    constraints: list,
    task,
    witness: list[Point],
    tolerance: str = "0",
    claimed_l1: str | None = None,
) -> Verification:
    checks: list[Check] = []

    def add(name: str, ok: bool, detail: str = "") -> bool:
        checks.append(Check(name=name, passed=ok, detail=detail))
        return ok

    names = [p.name for p in witness]
    if not add("same_categories", names == dataset.names, "categories match in chart order"):
        return Verification(valid=False, checks=checks)
    original = dataset.values()
    values = {p.name: F(p.value) for p in witness}

    bad = [n for n, v in values.items() if not in_domain(v, domain)]
    add("valid_domain", not bad, f"outside domain: {bad}" if bad else "all values in domain")
    add(
        "same_unit",
        domain.unit.casefold() == dataset.unit.casefold(),
        f"unit: {dataset.unit or 'none'}",
    )
    false_for_x = [c.id or c.type for c in constraints if not holds(c, values)]
    add(
        "satisfies_accessible_constraints",
        not false_for_x,
        f"violated: {false_for_x}" if false_for_x else f"{len(constraints)} constraint(s) hold",
    )
    false_for_d = [c.id or c.type for c in constraints if not holds(c, original)]
    add(
        "original_satisfies_constraints",
        not false_for_d,
        f"violated: {false_for_d}" if false_for_d else "source data satisfy the same constraints",
    )
    a0, a1 = answer(task, original), answer(task, values)
    add("answer_changes", answers_differ(a0, a1, F(tolerance)), f"{a0.text} -> {a1.text}")
    if claimed_l1 is not None:
        d = l1(original, values)
        add("l1_distance_matches", d == F(claimed_l1), f"recomputed {fmt(d)}")
    return Verification(valid=all(c.passed for c in checks), checks=checks)
