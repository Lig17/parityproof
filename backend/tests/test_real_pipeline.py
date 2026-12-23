"""Development-split regressions, the pilot runner with simulated replies, and the human-review merge."""
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("scipy")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.parsing import llm, llm_readings  # noqa: E402
from app.parsing.llm import AnthropicProvider  # noqa: E402
from app.parsing.llm_support import BudgetExceeded, Ledger, ProviderError  # noqa: E402
from app.parsing.offline import OfflineParser  # noqa: E402
from app.parsing.readings import read_offline  # noqa: E402
from app.schema.models import Dataset, Representation  # noqa: E402
from benchmark.real import model_systems, pilot, review  # noqa: E402
from benchmark.real.cases import build  # noqa: E402
from .test_robust import Stub, con, m, reply, sent  # noqa: E402


def chart(values: dict, title="Kits by center", unit="", **kw):
    return Dataset(title=title, unit=unit, points=[{"name": k, "value": v} for k, v in values.items()], **kw)


def labels(ds, text):
    s, = read_offline(ds, Representation(alt_text=text)).sentences
    return [r.label for r in s.readings]


YEARS = chart({"2005/06": 3, "2006/07": 5, "2007/08": 9}, "Revenue of the club from 2005/06 to 2007/08", "million euros")
LAND = chart({"United States": 9, "Germany": 5, "United Kingdom": 2}, "Number of museums by country")


# Sentence shapes seen in the development split. The names and numbers here are new.
@pytest.mark.parametrize("ds,text,want", [
    (YEARS, "Revenue of the club was at its lowest in 2005/2006.", ["2005/06 alone is lowest"]),
    (YEARS, "2007/2008 had the highest revenue.", ["2007/08 alone is highest"]),
    (LAND, "The USA has the highest number of museums.", ["United States alone is highest"]),
    (LAND, "The UK had the second lowest number of museums.", ["United Kingdom is ranked second lowest, with no tie"]),
    (LAND, "The number of museums was highest in Germany and lowest in the UK.",
     ["Germany alone is highest; United Kingdom alone is lowest"])])
def test_development_shapes(ds, text, want):
    assert labels(ds, text) == want


@pytest.mark.parametrize("text", ["The USA has the highest number of museums per person.", "The US economy is the highest."])
def test_new_shapes_stay_grounded(text):
    assert labels(LAND, text) == []


def test_an_initial_inside_a_name_does_not_end_the_sentence():
    ds = chart({"Ann B. Reed (1990-1994)": 4, "Cal Dorn (1994-1998)": 7})
    got = [s.text for s in OfflineParser(ds).sentences("They were Ann B. Reed and Cal Dorn. One had plan B. Reeds grew.")]
    assert got == ["They were Ann B. Reed and Cal Dorn.", "One had plan B.", "Reeds grew."]


def test_model_may_convert_full_numbers_and_absence_but_nothing_else():
    ds = chart({"Pine": 7049, "Oak": 0, "Fir": 40}, "Seeds sold (in 1,000s)", "1,000s")

    def read(text, **kw):
        c = con(type="exact", evidence=text[:-1], **kw)
        return llm_readings.read_with_llm(ds, Representation(alt_text=text), Stub(sent(0, [c]))).sentences[0]
    assert read("Pine sold 7,049,000 seeds.", value="7049", mentions=[m("Pine")]).readings
    assert read("There were no sales of Oak.", value="0", mentions=[m("Oak")]).readings
    assert read("Pine sold 7,049,000 seeds.", value="7.049", mentions=[m("Pine")]).reason == "invalid_output"
    assert read("Oak sold few seeds.", value="0", mentions=[m("Oak")]).reason == "invalid_output"
    assert read("Fir sold 40 seeds.", value="0.04", mentions=[m("Fir")]).reason == "invalid_output"


# -------------------------------------------------------------------- pilot, simulated replies only

CAPTION = "Center A has the most kits. Center C has the fewest kits."
CLAIMS = {0: [("top", "max", 0)], 1: [("top", "min", 2)]}


def case():
    return build("sim", chart({"Center A": 44, "Center B": 35, "Center C": 21}, unit="kits"), CAPTION, CLAIMS)


QA = {f"question_{n}": "determined" for n in range(1, 5)}


class Script:
    """Returns prepared outputs by system prompt and keeps a real ledger."""
    model, effort, max_tokens = "claude-opus-5-6", "medium", 8000

    def __init__(self, qa, single, multi, cap=5.0):
        self.out = {model_systems.QA_SYSTEM: qa, llm.PARSE_SYSTEM: single, llm_readings.READINGS_SYSTEM: multi}
        self.ledger = Ledger(cap)

    def complete(self, system, content, schema):
        import types
        held = self.ledger.reserve(self.model, system, content, schema, self.max_tokens)
        self.ledger.record(self.model, types.SimpleNamespace(input_tokens=1000, output_tokens=100), held=held, seconds=1.0)
        if isinstance(self.out[system], Exception):
            raise self.out[system]
        return self.out[system], self.model


def proposal(kind, who, quote):
    return {"type": "unique_extreme", "source": "alt_text", "quote": quote, "entities": [who], "op": "", "kind": kind,
            "direction": "", "value": "", "increment": "", "count": 0, "absolute": False}


A, C = "Center A has the most kits.", "Center C has the fewest kits."
SINGLE = {"constraints": [proposal("max", "Center A", A), proposal("min", "Center C", C)], "unresolved": [], "descriptive": []}
MULTI = {"sentences": [sent(0, [con(type="unique_extreme", kind="max", mentions=[m("Center A")], evidence=A)]),
                       sent(1, [con(type="unique_extreme", kind="min", mentions=[m("Center C")], evidence=C)])]}


def test_pilot_records_every_requested_measure(monkeypatch):
    c = case()
    monkeypatch.setitem(pilot.PILOT, "sim", ("simulated", CLAIMS))
    out, _ = pilot.run([c], Script(QA, SINGLE, MULTI))
    got = out["captions"][0]["systems"]
    assert c["labels"][:2] == ["determined"] * 2 and c["labels"][3] == "ambiguous"
    assert got["llm_single"]["pred"] == got["llm_multi"]["pred"] == c["labels"]
    assert got["llm_qa"]["usd"] == pytest.approx(0.006) and out["spent_total_usd"] == pytest.approx(0.018)
    assert [s["outcome"] for s in got["llm_multi"]["reading"]] == ["matches", "matches"]
    assert out["scores"]["llm_qa"]["false_assurance_count"] == c["labels"].count("ambiguous")
    per = out["per_system"]["llm_single"]
    assert per["counterexamples"]["found"] == per["counterexamples"]["consistent_with_annotated_claims"] > 0
    assert per["repairs"] == {"attempted": 1, "complete": 1, "checked": 1, "valid": 1}
    assert CAPTION not in json.dumps(out)  # the publishable file holds no caption text


def test_pilot_flags_a_misreading_and_its_false_counterexample(monkeypatch):
    c = build("sim", case()["dataset"], CAPTION, {0: [("top", "max", 0), ("b", 1, ">", 30)], 1: [("top", "min", 2)]})
    wrong = {"constraints": [proposal("min", "Center C", C)], "unresolved": [], "descriptive": [{"source": "alt_text", "quote": A}]}
    got = model_systems.run_case(c, Script(ProviderError("simulated"), wrong, ProviderError("simulated")))
    assert got["llm_qa"]["pred"] == ["abstain"] * 4 and got["llm_qa"]["error"] == "simulated"
    assert got["llm_multi"]["pred"] == ["abstain"] * 4 and got["llm_multi"]["usd"] > 0  # failures are charged and shown
    assert got["llm_single"]["pred"][0] == "ambiguous" and not all(got["llm_single"]["counterexamples"])


def test_pilot_stops_at_the_cap_and_keeps_finished_cases(monkeypatch):
    monkeypatch.setitem(pilot.PILOT, "sim", ("simulated", CLAIMS))
    out, done = pilot.run([case()] * 5, Script(QA, SINGLE, MULTI, cap=0.21))
    assert 0 < len(done) < 5 and "stopped before finishing" in out["language_model"] and out["spent_total_usd"] <= 0.21


def test_output_limit_is_an_error_not_an_answer():
    import types
    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=lambda **_: reply("{", "max_tokens")))
    p = AnthropicProvider("claude-opus-5-6", client=client, budget_usd=5)
    assert "max_tokens" in model_systems.run_case(case(), p)["llm_qa"]["error"]


def test_image_comparison_counts_missing_and_invented_categories():
    truth = chart({"Rye": 100, "Oat": 50, "Corn": 10})
    raw = {"readable": True, "chart_type": "bar", "points": [
        {"name": "Rye", "value": "101"}, {"name": "Oat", "value": "60"}, {"name": "Barley", "value": "3"}]}
    got = pilot.compare_points(raw, truth)
    assert (got["names_matched"], got["invented_names"], got["within_2_percent_of_largest"]) == (2, 1, 1)


# -------------------------------------------------------------------------------- human review

DRAFT = {"a": ["determined", "ambiguous", "unclear", "ambiguous"], "b": ["contradicted"] * 4, "c": ["ambiguous"] * 4}


def export(name, **captions):
    return {"kind": "parityproof-review", "reviewer": name, "captions": {
        k: {"blind": v, "claims": {"0": "yes"}, "note": ""} for k, v in captions.items()}}


def test_only_people_settle_a_difference():
    one = export("P", a=DRAFT["a"], b=DRAFT["b"])
    two = export("Q", a=["ambiguous", *DRAFT["a"][1:]])
    got = review.merge([one, two], DRAFT)
    assert got["final"] == {"b": DRAFT["b"]} and "c" not in got["final"]  # unseen captions get no label
    assert [(w["id"], w["question"]) for w in got["waiting"]] == [("a", 0)]
    choice = {"decisions": [{"id": "a", "question": 0, "label": "ambiguous", "reason": "a tie fits"}]}
    done = review.merge([one, two], DRAFT, choice)
    assert done["final"]["a"][0] == "ambiguous" and done["changed_from_draft"] == 1 and not done["waiting"]
    choice["decisions"][0]["reason"] = " "
    with pytest.raises(ValueError):
        review.merge([one, two], DRAFT, choice)


def test_agreeing_with_each_other_against_the_draft_still_needs_a_decision():
    both = [export(n, c=["determined"] * 4) for n in "PQ"]
    assert len(review.merge(both, DRAFT)["waiting"]) == 4
    rejected = export("P", b=DRAFT["b"])
    rejected["captions"]["b"]["claims"]["0"] = "no"
    assert len(review.merge([rejected], DRAFT)["waiting"]) == 4


def test_kappa_and_assignment():
    assert review.kappa([("ambiguous", "ambiguous"), ("determined", "determined")]) == 1
    assert review.kappa([("ambiguous", "ambiguous")] * 3) is None  # undefined when only one label is used
    pairs = [("ambiguous", "ambiguous")] * 20 + [("ambiguous", "determined")] * 5 + [
        ("determined", "ambiguous")] * 10 + [("determined", "determined")] * 15
    assert review.kappa(pairs) == pytest.approx(0.4)
    got = review.assign([str(i) for i in range(110)])
    a, b = got.values()
    assert len(a) == len(b) == 70 and a[:30] == b[:30] and len({*a, *b}) == 110


def test_review_page_cannot_be_broken_by_caption_text():
    html = review.page("label", {"items": [{"text": "</script><script>alert(1)</script>"}]})
    assert html.count("</script>") == 2 and "alert(1)</script>" not in html


def test_bad_exports_are_refused(tmp_path):
    f = tmp_path / "x.json"
    f.write_text(json.dumps(export("P", a=["determined", None, "unclear", "unclear"])))
    with pytest.raises(ValueError):
        review.load_review(f)
    with pytest.raises(ValueError):
        review.merge([export("P"), export("P")], DRAFT)


def test_blocked_call_is_not_swallowed():
    with pytest.raises(BudgetExceeded):
        model_systems.run_case(case(), Script(QA, SINGLE, MULTI, cap=0.01))


def test_oracle_vocabulary_covers_each_repair_statement():
    from app.repair.engine import candidates, validated
    ds = case()["dataset"]
    names, x = ds.names, [44, 35, 21]
    from benchmark.real.oracle import true_for
    seen = 0
    for _, cons in validated(ds, candidates(ds, [])):
        for c in cons:
            got = model_systems.as_claims(c, names)
            seen += got is not None
            assert got is None or all(true_for(g, x) for g in got)
    assert seen > 5
