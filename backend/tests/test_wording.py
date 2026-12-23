"""The wording checks on model output. All sentences are invented."""
import pytest

from app.parsing import llm_readings
from app.parsing.wording import check
from app.schema.models import Dataset, Representation

from .test_robust import Stub, con, m, sent


def chart(unit="kits", names=("Ash", "Birch", "Cedar", "Elm"), values=(45, 35, 12, 8), **kw):
    return Dataset(title="T", unit=unit, category_label="Tree", points=[
        {"name": n, "value": v} for n, v in zip(names, values)], **kw)


def first(ds, text, *sentences):
    return llm_readings.read_with_llm(ds, Representation(alt_text=text), Stub(*sentences)).sentences


@pytest.mark.parametrize("kind,text,value,op", [
    ("bound", "None of the trees is below 20.", "20", "<"),
    ("bound", "Ash has more than 20 kits.", "20", "<="),
    ("count_threshold", "Two trees are still growing after 30 days.", "30", "<"),
    ("exact", "Ash has over 20 kits.", "20", None),
    ("count_threshold", "Only 3 trees fall between 20 and 30.", "20", ">"),
    ("equal", "They were Ash and Elm.", None, None),
    ("tied_extreme", "Then come Ash and Elm.", None, None)])
def test_a_constraint_against_the_wording_is_rejected(kind, text, value, op):
    with pytest.raises(ValueError):
        check(kind, text, "kits", value, op)


@pytest.mark.parametrize("kind,text,value,op", [
    ("all_bound", "None of the trees is below 20.", "20", ">="),
    ("bound", "Ash has 20 or more kits.", "20", ">="),
    ("bound", "Ash has about 20 kits.", "20", ">="),
    ("exact", "Ash has 20 kits, more than Elm.", "20", None),
    ("equal", "Ash and Elm have the same amount.", None, None),
    ("unique_extreme", "Most kits came from Ash.", None, None)])
def test_a_constraint_that_fits_the_wording_passes(kind, text, value, op):
    check(kind, text, "kits", value, op)


@pytest.mark.parametrize("unit,text,wrong,right", [
    ("%", "Ash reached 0.8.", "0.8", "80"), ("thousand kits", "Ash had 45,000 kits.", "45000", "45")])
def test_numbers_written_in_another_scale_are_converted_and_noted(unit, text, wrong, right):
    def read(value):
        return first(chart(unit), text, sent(0, [con(type="exact", value=value, mentions=[m("Ash")], evidence="Ash")]))[0]
    assert read(wrong).readings[0].constraints[0].value == read(right).readings[0].constraints[0].value == right
    assert any("is taken as" in a for a in read(wrong).readings[0].assumptions)
    assert not any("is taken as" in a for a in read(right).readings[0].assumptions)


def test_two_categories_named_as_lowest_are_not_only_read_as_a_tie():
    c = con(type="tied_extreme", kind="min", mentions=[m("Cedar"), m("Elm")], evidence="The lowest")
    text = "The lowest were Cedar and Elm."
    assert [r.constraints[0].type for r in first(chart(), text, sent(0, [c]))[0].readings] == ["tied_extreme", "leading_set"]
    text = "The lowest were Cedar and Elm, which are tied."
    assert len(first(chart(), text, sent(0, [c]))[0].readings) == 1


def test_a_back_reference_reaches_only_names_already_given():
    text = "Ash leads. Birch is second highest. Both of these have more than 30."
    lead = sent(0, [con(type="unique_extreme", kind="max", mentions=[m("Ash")], evidence="Ash leads")])
    rank = sent(1, [con(type="rank", kind="max", count=2, mentions=[m("Birch")], evidence="Birch")])
    def third(*names):
        limit = con(type="bound", op=">", value="30", mentions=[m(n) for n in names], evidence="more than 30")
        return first(chart(), text, lead, rank, sent(2, [limit]))[2]
    assert "Ash is taken from an earlier sentence" in third("Ash", "Birch").readings[0].assumptions
    assert third("Ash", "Elm").reason == "invalid_output"


def test_a_steady_change_covers_every_step():
    years = chart(names=("2003", "2002", "2001", "2000"), values=(9, 8, 5, 2))
    c = con(type="sequence_trend", direction="increasing", mentions=[m("2000"), m("2003")], evidence="from 2000 to 2003")
    got = first(years, "It rose steadily from 2000 to 2003.", sent(0, [c]))[0].readings[0]
    assert got.constraints[0].entities == ["2000", "2001", "2002", "2003"]


def test_quotes_may_be_shortened_but_not_invented():
    text = "The \u00ab Ash \u00bb group, as expected, leads."
    def read(evidence):
        return first(chart(), text, sent(0, [con(type="unique_extreme", kind="max", mentions=[m("Ash")], evidence=evidence)]))[0]
    assert read("The Ash group... leads").readings
    assert read("leads... The Ash group").reason == "invalid_output" and read("...").reason == "invalid_output"


def test_a_reading_that_ignores_a_named_category_is_rejected():
    text = "Ash leads and Elm is lowest."
    top = con(type="unique_extreme", kind="max", mentions=[m("Ash")], evidence="Ash leads")
    low = con(type="unique_extreme", kind="min", mentions=[m("Elm")], evidence="Elm is lowest")
    assert first(chart(), text, sent(0, [top, low]))[0].readings
    assert "leaves out what the sentence says about Elm" in first(chart(), text, sent(0, [top]))[0].detail
    ds = chart(names=("York", "New York", "Leeds", "Hull"))
    top = con(type="unique_extreme", kind="max", mentions=[m("New York")], evidence="New York leads")
    assert first(ds, "New York leads.", sent(0, [top]))[0].readings


@pytest.mark.parametrize("surface,name,ok", [
    ("Sport memorabilia", "Sports memorabilia", True), ("Sport memorabilia", "Sporting goods", False),
    ("USA", "United States", True), ("UK", "United Kingdom", True), ("Obama", "Barack Obama (2009-2017)", True),
    ("January", "Jan", True), ("the most", "Ash", False), ("Airline tickets", "Airline ticketes", True),
    ("York", "New York", True), ("Sales", "Ash", False)])
def test_a_phrase_must_visibly_mean_the_category(surface, name, ok):
    from app.parsing.wording import check_category
    names = ["Sports memorabilia", "Sporting goods", "United States", "United Kingdom", "Barack Obama (2009-2017)",
             "Jan", "Ash", "Airline ticketes", "New York"]
    if ok:
        check_category(surface, name, names)
    else:
        with pytest.raises(ValueError):
            check_category(surface, name, names)


def test_the_remaining_ones_means_all_of_them_even_if_the_model_lists_one():
    text = "Ash leads. The remaining trees are all under 40."
    lead = sent(0, [con(type="unique_extreme", kind="max", mentions=[m("Ash")], evidence="Ash leads")])
    limit = con(type="bound", op="<", value="40", mentions=[m("Elm", "The remaining trees")], evidence="under 40")
    got = first(chart(), text, lead, sent(1, [limit]))[1].readings[0]
    assert {c.entity for c in got.constraints} == {"Birch", "Cedar", "Elm"}


def test_these_cannot_reach_a_category_the_text_never_named():
    text = "Ash leads. These trees have more than 10."
    lead = sent(0, [con(type="unique_extreme", kind="max", mentions=[m("Ash")], evidence="Ash leads")])
    limit = con(type="bound", op=">", value="10", mentions=[m("Birch", "These trees")], evidence="more than 10")
    assert "has not named" in first(chart(), text, lead, sent(1, [limit]))[1].detail


def test_claims_without_categories_may_leave_the_list_out():
    c = {"type": "all_bound", "op": ">", "value": "5", "evidence": "more than 5"}
    class PerType(Stub):
        def complete(self, *_):
            return self.out, "stub"
    out = PerType(sent(0, [c]))
    got = llm_readings.read_with_llm(chart(), Representation(alt_text="All trees have more than 5 kits."), out)
    assert got.sentences[0].readings[0].constraints[0].type == "all_bound"
