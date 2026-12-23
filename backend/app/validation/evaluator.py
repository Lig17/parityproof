"""Pure-Python semantics over exact rationals.

This is the independent side of ParityProof: it must never import Z3 or the encoder, so an
encoding bug cannot also hide in the check that is meant to catch it.
"""
from __future__ import annotations

from fractions import Fraction as F

from ..schema.models import Answer, Dataset, Domain
from ..schema.numbers import fmt

Values = dict[str, F]


def _cmp(a: F, op: str, b: F) -> bool:
    if op == ">":
        return a > b
    if op == ">=":
        return a >= b
    if op == "<":
        return a < b
    if op == "<=":
        return a <= b
    raise ValueError(f"unsupported operator {op!r}")


def holds(c, values: Values) -> bool:
    """Truth of one constraint for a complete assignment, in chart order."""
    seq = list(values.values())
    t = c.type
    if t == "exact":
        return values[c.entity] == F(c.value)
    if t == "rounded":
        return abs(values[c.entity] - F(c.value)) * 2 <= F(c.increment)
    if t == "bound":
        return _cmp(values[c.entity], c.op, F(c.value))
    if t == "all_bound":
        return all(_cmp(v, c.op, F(c.value)) for v in seq)
    if t == "count_threshold":
        return sum(_cmp(v, c.op, F(c.value)) for v in seq) == c.count
    if t == "total":
        return sum(seq) == F(c.value)
    if t == "compare":
        return _cmp(values[c.left], c.op, values[c.right])
    if t == "equal":
        return values[c.left] == values[c.right]
    if t == "difference":
        d = values[c.left] - values[c.right]
        return (abs(d) if c.absolute else d) == F(c.value)
    if t in ("unique_extreme", "tied_extreme"):
        best = max(seq) if c.kind == "max" else min(seq)
        named = {c.entity} if t == "unique_extreme" else set(c.entities)
        return {n for n, v in values.items() if v == best} == named
    if t == "extreme_value":
        return (max(seq) if c.kind == "max" else min(seq)) == F(c.value)
    if t == "min_count":
        return sum(_cmp(v, c.op, F(c.value)) for v in seq) >= c.count
    if t == "rank":
        x = values[c.entity]
        others = [v for n, v in values.items() if n != c.entity]
        beyond = sum(v > x if c.kind == "max" else v < x for v in others)
        return beyond == c.rank - 1 and x not in others
    if t == "leading_set":
        named = [values[n] for n in c.entities]
        rest = [v for n, v in values.items() if n not in c.entities]
        return not rest or (min(named) > max(rest) if c.kind == "max" else max(named) < min(rest))
    if t in ("trend", "sequence_trend"):
        if t == "sequence_trend":
            seq = [values[n] for n in c.entities]
        steps = [b - a for a, b in zip(seq, seq[1:])]
        return {
            "increasing": all(d > 0 for d in steps),
            "decreasing": all(d < 0 for d in steps),
            "constant": all(d == 0 for d in steps),
            "nondecreasing": all(d >= 0 for d in steps),
            "nonincreasing": all(d <= 0 for d in steps),
        }[c.direction]
    raise ValueError(f"unsupported constraint type {t!r}")


def in_domain(v: F, domain: Domain) -> bool:
    return (
        F(domain.minimum) <= v <= F(domain.maximum) and (v / F(domain.step)).denominator == 1
    )


TREND_TEXT = {
    "increasing": "strictly increasing",
    "decreasing": "strictly decreasing",
    "constant": "constant",
    "nondecreasing": "non-decreasing with at least one plateau",
    "nonincreasing": "non-increasing with at least one plateau",
    "mixed": "mixed (both rises and falls)",
}


def classify_trend(seq: list[F]) -> str:
    signs = {(b > a) - (b < a) for a, b in zip(seq, seq[1:])}
    if signs == {1}:
        return "increasing"
    if signs == {-1}:
        return "decreasing"
    if signs == {0}:
        return "constant"
    if signs == {0, 1}:
        return "nondecreasing"
    if signs == {0, -1}:
        return "nonincreasing"
    return "mixed"


def answer(task, values: Values, unit: str = "") -> Answer:
    u = "" if not unit else unit if unit == "%" else f" {unit}"
    t = task.type
    if t == "lookup":
        v = fmt(values[task.entity])
        return Answer(kind="number", value=v, text=f"{v}{u}")
    if t in ("maximum", "minimum"):
        best = (max if t == "maximum" else min)(values.values())
        names = [n for n, v in values.items() if v == best]
        text = names[0] if len(names) == 1 else "Tie: " + ", ".join(names)
        return Answer(kind="entities", entities=names, text=text)
    if t == "ordering":
        a, b = values[task.left], values[task.right]
        label = "greater" if a > b else "less" if a < b else "equal"
        phrase = {"greater": "is greater than", "less": "is less than", "equal": "equals"}[label]
        return Answer(kind="label", value=label, text=f"{task.left} {phrase} {task.right}")
    if t == "difference":
        v = fmt(values[task.left] - values[task.right])
        return Answer(kind="number", value=v, text=f"{v}{u}")
    if t == "threshold":
        yes = _cmp(values[task.entity], task.op, F(task.value))
        return Answer(kind="label", value=str(yes).lower(), text="Yes" if yes else "No")
    if t == "trend":
        label = classify_trend(list(values.values()))
        return Answer(kind="label", value=label, text=TREND_TEXT[label].capitalize())
    raise ValueError(f"unsupported task type {t!r}")


def answers_differ(a: Answer, b: Answer, tolerance: F = F(0)) -> bool:
    if a.kind != b.kind:
        return True
    if a.kind == "number":
        return abs(F(a.value) - F(b.value)) > tolerance
    if a.kind == "entities":
        return set(a.entities) != set(b.entities)
    return a.value != b.value


OP_TEXT = {">": "more than", ">=": "at least", "<": "less than", "<=": "at most"}


def question(task, dataset: Dataset) -> str:
    noun = dataset.category_label.lower()
    t = task.type
    if t == "lookup":
        return f"What is the value for {task.entity}?"
    if t == "maximum":
        return f"Which {noun} has the highest value?"
    if t == "minimum":
        return f"Which {noun} has the lowest value?"
    if t == "ordering":
        return f"How does {task.left} compare with {task.right}?"
    if t == "difference":
        return f"What is {task.left} minus {task.right}?"
    if t == "threshold":
        return f"Is the value for {task.entity} {OP_TEXT[task.op]} {task.value}?"
    return "What is the overall trend?"
