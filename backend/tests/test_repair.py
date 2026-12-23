import random
from fractions import Fraction as F

import pytest

from app.parsing.offline import OfflineParser
from app.repair.engine import candidates, full_table, repair, select, validated
from app.schema.models import Representation
from app.solvers.audit import audit
from app.validation.evaluator import holds

from .util import dom, ds, req

TEXT = "Three community centers received a total of 100 kits. Center C received the fewest."
ALL = [{"type": "maximum"}, {"type": "minimum"}, {"type": "lookup", "entity": "Center B"},
       {"type": "ordering", "left": "Center A", "right": "Center B"},
       {"type": "difference", "left": "Center A", "right": "Center C"},
       {"type": "threshold", "entity": "Center A", "op": ">", "value": 40}]


def test_repair_is_true_minimal_and_reaudits():
    r = repair(req(TEXT))
    assert r.status == "repaired" and len(r.additions) == 1
    assert [x.status for x in r.before] == ["AMBIGUOUS"] and [x.status for x in r.after] == ["DETERMINED"]
    again = audit(req(r.proposed.alt_text))
    assert again.results[0].status == "DETERMINED"


@pytest.mark.parametrize("values", [(45, 35, 20), (40, 40, 20), (30, 30, 30), (0, 0, 7)])
def test_multi_task_repair(values):
    q = req("", ALL, values=values)
    r = repair(q)
    assert r.status == "repaired"
    data = ds(values).values()
    assert all(holds(a.constraint, data) for a in r.additions)
    out = audit(req(r.proposed.alt_text, ALL, values=values))
    assert {x.status for x in out.results} == {"DETERMINED"}


def test_every_candidate_is_true_and_reparses():
    rng = random.Random(3)
    for _ in range(25):
        vals = [rng.randrange(-5, 6) for _ in range(rng.randrange(2, 6))]
        d = ds(vals, chart_type="line")
        sentences = candidates(d, [])
        ok = validated(d, sentences)
        assert len(ok) == len(sentences), set(sentences) - {t for t, _ in ok}


def test_contradiction_is_removed_then_repaired():
    r = repair(req("Center B received the most kits. Center C received 20 kits."))
    assert r.status == "repaired" and r.corrections[0].action == "remove"
    assert "Center B received the most" not in r.proposed.alt_text


def test_false_table_row_is_corrected():
    r = repair(req(table="Center,Value\nCenter A,45\nCenter B,53\nCenter C,20"))
    assert r.corrections[0].replacement == "Center B,35" and "Center B,35" in r.proposed.table
    assert r.status == "repaired" and not r.additions


def test_blocked_and_not_needed():
    assert repair(req("It went well.")).status == "blocked"
    assert repair(req("Center A received the most kits.")).status == "not_needed"


def test_long_repair_offers_table():
    vals = (10, 20, 30, 40, 5)
    tasks = [{"type": "lookup", "entity": f"Center {c}"} for c in "ABCDE"]
    r = repair(req("", tasks, values=vals))
    assert r.table_recommended and "table" in r.table_reason


def test_full_table_round_trips():
    d = ds((1, 2), names=['A, "quoted"', "Plain"])
    r = OfflineParser(d).parse(Representation(table=full_table(d)))
    assert [F(c.value) for c in r.constraints] == [1, 2] and not r.unresolved


def test_cover_selection_exact_and_greedy():
    cover, weight = [{0, 1}, {2, 3}, {0, 1, 2}, {3}, {0, 1, 2, 3}], [3, 3, 3, 1, 9]
    assert select(cover, weight, {0, 1, 2, 3})[0] == [2, 3]
    big = [{i} for i in range(14)] + [set(range(14))]
    chosen, how = select(big, [5] * 15, set(range(14)))
    assert chosen == [14] and "greedy" in how
    assert select([{0}, set()], [1, 1], {0, 1})[0] == [0]


def test_rounded_domain():
    r = repair(req("", [{"type": "lookup", "entity": "Center A"}], values=("0.5", "0.25", "0"), domain=dom(0, 1, "0.05")))
    assert r.status == "repaired" and "0.5" in r.proposed.alt_text


@pytest.mark.parametrize("values", [(55, 50, 10, 10), (1, 5, 2, 9), (3, 3, 4, 8), (1, 9, 2, 8, 3, 7, 4)])
def test_trends_needing_several_statements(values):
    q = dict(tasks=[{"type": "trend"}], values=values, chart_type="line")
    r = repair(req("", **q))
    assert r.status == "repaired" and all(a.jointly_resolves or a.resolves for a in r.additions)
    assert audit(req(r.proposed.alt_text, **q)).results[0].status == "DETERMINED"
    for skip in range(len(r.additions)):  # irredundant
        text = " ".join(a.text for i, a in enumerate(r.additions) if i != skip)
        assert audit(req(text, **q)).results[0].status == "AMBIGUOUS"


def test_repair_search_has_an_overall_budget(monkeypatch):
    from app.repair import engine
    monkeypatch.setattr(engine, "BUDGET_FACTOR", 0)
    r = repair(req("", ALL))
    assert r.status == "partial" and "ran out of time" in r.message
