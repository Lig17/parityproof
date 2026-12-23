"""Exact semantics, witnesses and the four statuses."""
import itertools
import random
from fractions import Fraction as F

import pytest
import z3

from app.constraints.encoder import Encoder
from app.schema.models import (
    AllBound, Bound, Compare, CountThreshold, Difference, DifferenceTask, Equal, Exact, ExtremeValue,
    Lookup, Maximum, Minimum, MinCount, Ordering, Point, Rank, Rounded, LeadingSet, SequenceTrend, Threshold, TiedExtreme, Total, Trend, TrendTask,
    UniqueExtreme,
)
from app.solvers import audit as audit_mod
from app.solvers.audit import InputError, audit
from app.solvers.engine import Search
from app.validation.evaluator import answer, answers_differ, holds
from app.witnesses.verifier import l1, verify_witness

from .util import SPAN, dom, ds, req

KW = {"span": SPAN, "origin": "user"}
A, B, C = "Center A", "Center B", "Center C"
ALL_CONSTRAINTS = [
    Exact(entity=A, value=2, **KW), Rounded(entity=A, value=2, increment=2, **KW),
    Rounded(entity=B, value=2, increment=1, **KW),
    *[Bound(entity=B, op=o, value="1.5", **KW) for o in (">", ">=", "<", "<=")],
    *[AllBound(op=o, value=1, **KW) for o in (">", ">=", "<", "<=")],
    *[CountThreshold(count=k, op=">", value=1, **KW) for k in (0, 1, 2)],
    Total(value=5, **KW), Total(value="5.5", **KW),
    *[Compare(left=A, right=B, op=o, **KW) for o in (">", ">=", "<", "<=")],
    Equal(left=A, right=C, **KW), Difference(left=A, right=B, value=-1, **KW),
    Difference(left=A, right=B, value=1, absolute=True, **KW),
    *[UniqueExtreme(kind=k, entity=B, **KW) for k in ("max", "min")],
    *[TiedExtreme(kind=k, entities=[A, C], **KW) for k in ("max", "min")],
    *[ExtremeValue(kind=k, value=2, **KW) for k in ("max", "min")],
    *[Rank(kind=k, rank=r, entity=B, **KW) for k in ("max", "min") for r in (2, 3)],
    *[LeadingSet(kind=k, entities=e, **KW) for k in ("max", "min") for e in ([A, C], [A, B, C])],
    *[SequenceTrend(direction=d, entities=e, **KW)
      for d in ("increasing", "decreasing", "constant", "nondecreasing", "nonincreasing") for e in ([C, A], [B, A, C])],
    *[MinCount(count=k, op="<", value=2, **KW) for k in (1, 2, 3)],
    *[Trend(direction=d, **KW) for d in ("increasing", "decreasing", "constant", "nondecreasing", "nonincreasing")],
]
ALL_TASKS = [
    Lookup(entity=B), Maximum(), Minimum(), Ordering(left=A, right=B), DifferenceTask(left=C, right=A),
    *[Threshold(entity=A, op=o, value=2) for o in (">", ">=", "<", "<=")], TrendTask(),
]
GRID = list(itertools.product(range(4), repeat=3))


def test_encoder_agrees_with_independent_evaluator_everywhere():
    """Every constraint type on every point of a 4x4x4 grid."""
    enc = Encoder(ds((1, 2, 3), chart_type="line"), dom(0, 3))
    for c in ALL_CONSTRAINTS:
        expr = enc.constraint(c)
        for p in GRID:
            sub = [(k, z3.IntVal(v, enc.ctx)) for k, v in zip(enc.k, p)]
            got = z3.is_true(z3.simplify(z3.substitute(expr, *sub)))
            assert got == holds(c, dict(zip((A, B, C), map(F, p)))), (c, p)


@pytest.mark.parametrize("original", [(1, 2, 3), (3, 3, 1), (2, 2, 2), (0, 2, 2), (3, 1, 1), (1, 3, 0)])
def test_answer_change_agrees_with_evaluator(original):
    data = ds(original, chart_type="line")
    enc = Encoder(data, dom(0, 3))
    for t in ALL_TASKS:
        for tol in (F(0), F(1)):
            expr = enc.answer_changed(t, tol)
            for p in GRID:
                sub = [(k, z3.IntVal(v, enc.ctx)) for k, v in zip(enc.k, p)]
                got = z3.is_true(z3.simplify(z3.substitute(expr, *sub)))
                now = answer(t, dict(zip((A, B, C), map(F, p))))
                assert got == answers_differ(answer(t, data.values()), now, tol), (t, p)


def test_status_minimum_and_tie_break_match_brute_force():
    rng = random.Random(7)
    seen = set()
    for _ in range(150):
        original = tuple(rng.randrange(4) for _ in range(3))
        data, V = ds(original, chart_type="line"), data_values(original)
        cons = [c for c in rng.sample(ALL_CONSTRAINTS, 6) if holds(c, V)][:3]
        task = rng.choice(ALL_TASKS)
        alts = [
            X for X in map(data_values, GRID) if all(holds(c, X) for c in cons)
            and answers_differ(answer(task, V), answer(task, X))]
        got = Search(data, dom(0, 3), cons, 5000).run(task)
        assert got.status == ("sat" if alts else "unsat")
        seen.add(got.status)
        if alts:
            best = min(alts, key=lambda X: (l1(V, X), sum(V[k] != X[k] for k in V), tuple(X.values())))
            assert got.minimal and got.tie_break_complete
            assert tuple(got.values) == tuple(best.values())
    assert seen == {"sat", "unsat"}


def data_values(p):
    return dict(zip((A, B, C), map(F, p)))


def one(**kw):
    return audit(req(**kw)).results[0]


def test_flagship_scenario():
    text = "Three community centers received a total of 100 kits. Center C received the fewest."
    r = one(text=text)
    w = r.witness
    assert r.status == "AMBIGUOUS" and w.verification.valid and w.minimality == "proven"
    assert sum(F(p.value) for p in w.values) == 100
    assert w.answer.entities == [A, B] and w.l1_distance == "10"
    # Strict variant: a single different winner.
    s = one(text=text, options={"prefer_unique_alternative": True}).witness
    assert s.answer.entities == [B] and s.l1_distance == "12"
    assert "untied" in s.minimality_scope


def test_witness_follows_the_data_not_the_example():
    r = one(text="The total is 60. Center A received the fewest.", values=(5, 15, 40))
    assert r.witness.answer.entities != [C]
    assert sum(F(p.value) for p in r.witness.values) == 60


@pytest.mark.parametrize("task", [
    {"type": "maximum"}, {"type": "minimum"}, {"type": "lookup", "entity": A},
    {"type": "ordering", "left": A, "right": B}, {"type": "difference", "left": A, "right": C},
    {"type": "threshold", "entity": A, "op": ">", "value": 40}, {"type": "trend"}])
def test_complete_table_determines_every_task(task):
    table = "Center,Value\nCenter A,45\nCenter B,35\nCenter C,20"
    r = one(tasks=[task], table=table, chart_type="line")
    assert r.status == "DETERMINED" and r.solver_status == "unsat"


def test_empty_representation_is_ambiguous():
    assert one(text="").status == "AMBIGUOUS"


def test_contradiction_names_the_false_statement():
    r = one(text="Center B received the most kits. Center C received 20 kits.")
    assert r.status == "CONTRADICTED" and [c.span.text for c in r.violated] == ["Center B received the most kits."]


def test_tie_is_not_a_unique_maximum():
    assert one(text="Center A received the most kits.", values=(40, 40, 20)).status == "CONTRADICTED"
    r = one(text="Center A and Center B tied for the most kits.", values=(40, 40, 20))
    assert r.status == "DETERMINED" and r.original_answer.entities == [A, B]


def test_unresolved_text_blocks_any_conclusion():
    r = one(text="Center A received 45 kits. It was a good year.", tasks=[{"type": "lookup", "entity": A}])
    assert r.status == "UNVERIFIED" and r.witness is None and "good year" in r.reasons[0]


def test_unsigned_difference_leaves_order_open():
    r = one(text="The difference between Center A and Center B is 10.",
            tasks=[{"type": "ordering", "left": A, "right": B}])
    assert r.status == "AMBIGUOUS" and r.witness.answer.value == "less"


def test_decimals_are_exact_and_tolerance_applies():
    base = dict(values=("0.1", "0.2", "0.3"), domain=dom(0, 1, "0.1"), tasks=[{"type": "lookup", "entity": A}])
    text = "The total is 0.6. Center B has 0.2. Center C has 0.3."
    assert one(text=text, **base).status == "DETERMINED"
    text = "Center A has 0.1, rounded to the nearest 0.2."
    assert one(text=text, **base).status == "AMBIGUOUS"
    assert one(text=text, options={"tolerance": "0.1"}, **base).status == "DETERMINED"


def test_domain_changes_the_verdict():
    text = "Center A received at least 45 kits."
    task = [{"type": "lookup", "entity": A}]
    assert one(text=text, tasks=task).status == "AMBIGUOUS"
    assert one(text=text, tasks=task, domain=dom(0, 45)).status == "DETERMINED"


def test_negative_values():
    d = dom(-10, 10)
    r = one(text="Center A received the least.", values=(-5, 0, 5), domain=d, tasks=[{"type": "minimum"}])
    assert r.status == "DETERMINED"


def test_timeout_is_unverified(monkeypatch):
    monkeypatch.setattr(Search, "check", lambda self, *a: ("unknown", []))
    r = one(text="Center C received the fewest.")
    assert r.status == "UNVERIFIED" and r.solver_status == "unknown"


def test_exhausted_budget_is_unknown():
    s = Search(ds(), dom(), [], 0)
    assert s.run(Maximum()).status == "unknown"


def test_timeout_during_minimisation_is_disclosed(monkeypatch):
    real, calls = Search.check, []

    def flaky(self, *a):
        calls.append(1)
        return real(self, *a) if len(calls) == 1 else ("unknown", [])
    monkeypatch.setattr(Search, "check", flaky)
    r = one(text="Center C received the fewest.")
    assert r.status == "AMBIGUOUS" and r.witness.verification.valid
    assert r.witness.minimality == "not_established" and r.witness.tie_break == "incomplete"


def test_bad_solver_model_is_never_reported(monkeypatch):
    real = Search.run

    def lie(self, *a, **k):
        out = real(self, *a, **k)
        out.values = [F(45), F(35), F(21)]
        return out
    monkeypatch.setattr(Search, "run", lie)
    r = one(text="The total is 100. Center C received the fewest.")
    assert r.status == "UNVERIFIED" and r.witness is None


@pytest.mark.parametrize("values,failed", [
    ((40, 40, 21), "satisfies_accessible_constraints"), ((45, 35, 20), "answer_changes"),
    ((-1, 81, 20), "valid_domain"), (("39.5", "40.5", 20), "valid_domain")])
def test_verifier_rejects_invalid_witnesses(values, failed):
    cons = [Total(value=100, **KW)]
    v = verify_witness(ds(), dom(), cons, Maximum(), [Point(name=n, value=x) for n, x in zip((A, B, C), values)])
    assert not v.valid and failed in [c.name for c in v.checks if not c.passed]


def test_verifier_checks_names_and_distance():
    pts = [Point(name=n, value=x) for n, x in zip((A, B, C), (35, 45, 20))]
    assert verify_witness(ds(), dom(), [], Maximum(), pts, claimed_l1="20").valid
    assert not verify_witness(ds(), dom(), [], Maximum(), pts, claimed_l1="19").valid
    assert not verify_witness(ds(), dom(), [], Maximum(), pts[:2]).valid


def test_inputs_are_checked():
    for bad in (dict(values=(45, 35, 200)), dict(tasks=[{"type": "trend"}]),
                dict(tasks=[{"type": "lookup", "entity": "Nope"}]), dict(provenance="image", confirmed=False)):
        with pytest.raises(InputError):
            one(**bad)


def test_verifier_module_does_not_depend_on_z3():
    import subprocess
    import sys
    code = "import sys, app.witnesses.verifier; sys.exit('z3' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0
    assert audit_mod.LIMITATIONS
