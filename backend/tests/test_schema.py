from fractions import Fraction as F

import pytest
from pydantic import TypeAdapter, ValidationError

from app.schema.models import Constraint, Dataset, Domain, domain_errors
from app.schema.numbers import fmt, parse_number

from .util import dom, ds


@pytest.mark.parametrize("raw,out", [("1,234.50", "1234.50"), (0.1, "0.1"), ("\u22125", "-5"), (7, "7")])
def test_numbers_keep_precision(raw, out):
    assert parse_number(raw) == out


@pytest.mark.parametrize("raw", [True, None, "", "1,5", "1e5", "NaN", "inf", "1/2", "٣", "0.1234567", "9" * 14, "__import__('os')"])
def test_bad_numbers_rejected(raw):
    with pytest.raises(ValueError):
        parse_number(raw)


@pytest.mark.parametrize("f,s", [(F(1, 10), "0.1"), (F(-1, 4), "-0.25"), (F(3), "3"), (F(-5, 100), "-0.05")])
def test_fmt(f, s):
    assert fmt(f) == s


def test_duplicate_names_and_extra_fields_rejected():
    with pytest.raises(ValidationError, match="duplicate"):
        ds((1, 2), names=["North", "north"])
    with pytest.raises(ValidationError):
        Dataset(points=[{"name": "a", "value": 1}, {"name": "b", "value": 2}], evil=1)
    with pytest.raises(ValidationError):
        ds((1, 2), names=["<e0>", "b"])


def test_domain_rules():
    with pytest.raises(ValidationError):
        Domain(minimum=0, maximum=10, step="0.3")
    with pytest.raises(ValidationError):
        Domain(minimum=10, maximum=0)
    assert domain_errors(ds((45, 35, 101)), dom())
    assert domain_errors(ds(("45.5", 35, 1)), dom())
    assert domain_errors(ds(), dom(unit="boxes"))
    assert not domain_errors(ds(), dom())


@pytest.mark.parametrize("bad", [
    {"type": "python", "code": "1"},
    {"type": "bound", "entity": "A", "op": "!=", "value": 1},
    {"type": "exact", "entity": "A"},
    {"type": "compare", "left": "A", "right": "A", "op": ">"},
    {"type": "tied_extreme", "kind": "max", "entities": ["A", "A"]},
    {"type": "rounded", "entity": "A", "value": 1, "increment": 0},
])
def test_only_allowlisted_constraints(bad):
    span = {"source": "alt_text", "start": 0, "end": 1, "text": "x"}
    with pytest.raises(ValidationError):
        TypeAdapter(Constraint).validate_python({**bad, "span": span, "origin": "user"})


def test_constraint_needs_span():
    with pytest.raises(ValidationError):
        TypeAdapter(Constraint).validate_python({"type": "total", "value": 1, "origin": "user"})
