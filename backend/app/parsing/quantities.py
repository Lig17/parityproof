"""Numbers as people write them: scale words, currency marks, hedges and stated precision."""
from __future__ import annotations

import re
from fractions import Fraction as F

from ..schema.numbers import fmt, parse_number
from .offline import NUM, WORDS

SCALES = {"thousand": 10**3, "k": 10**3, "million": 10**6, "millions": 10**6, "m": 10**6,
          "mil": 10**6, "billion": 10**9, "billions": 10**9, "bn": 10**9, "trillion": 10**12}
QUANTITY = re.compile(
    rf"(?P<cur>[$£€])? ?(?P<num>(?<![\w.]){NUM}|\b(?:{'|'.join(WORDS)})\b)"
    r" ?(?P<scale>thousand|millions?|mil|billions?|bn|trillion|k|m)?(?![A-Za-z]) ?(?P<pct>%|per ?cent\b)?", re.I)
APPROX = r"(?:about|around|approximately|approx\.?|roughly|circa|some|near(?:ly)? to|close to)"
BELOW = r"(?:just under|slightly under|just below|a little under|nearly|almost|just shy of|slightly less than)"
ABOVE = r"(?:just over|slightly over|just above|a little over|slightly above|slightly more than)"


def unit_scale(unit: str) -> int:
    if m := re.match(r"(1,?000(?:,?000)*)(?:s\b| |$)", unit):
        return int(m[1].replace(",", ""))
    for word in unit.casefold().split():
        if word in SCALES and len(word) > 2:
            return SCALES[word]
    return 1


def convert(m: re.Match, unit: str) -> F:
    """Value of a matched quantity in chart units. Raises ValueError on a unit mismatch."""
    raw = m["num"]
    value = F(WORDS[raw.lower()]) if raw.lower() in WORDS else F(parse_number(raw))
    if m["pct"] and unit != "%":
        raise ValueError("a percentage is stated but the chart unit is not %")
    if m["cur"]:
        want = {"$": r"usd|u\.s\. dollar|dollar|\$", "£": r"gbp|pound|£", "€": r"eur|€"}[m["cur"]]
        named = re.search(r"usd|dollar|gbp|pound|eur|yen|rupee|yuan|franc|krona|[$£€]", unit, re.I)
        if named and not re.search(want, unit, re.I):
            raise ValueError("the currency symbol does not match the chart unit")
    base = unit_scale(unit)
    if m["scale"]:
        return value * SCALES[m["scale"].lower()] / base
    return value


def stated_step(m: re.Match, unit: str) -> F:
    """Size of the last significant digit written: 31,000 -> 1000, 4.5 -> 0.1."""
    raw = m["num"].replace(",", "").lstrip("-\u2212")
    if raw.lower() in WORDS:
        step = F(1)
    elif "." in raw:
        step = F(1, 10 ** len(raw.split(".")[1]))
    else:
        zeros = len(raw) - len(raw.rstrip("0")) if raw.strip("0") else 0
        step = F(10**zeros)
    return step * SCALES[m["scale"].lower()] / unit_scale(unit) if m["scale"] else step


def _representable(v: F) -> bool:
    return (v * 10**6).denominator == 1


def number_readings(entity: str, value: F, step: F, hedge: str) -> list[tuple[str, list[dict]]]:
    """Admissible meanings of "<entity> is [hedge] <value>", most literal first."""
    def between(lo: F, hi: F, lo_op=">=", hi_op="<="):
        lo, hi = (F(round(x * 10**6), 10**6) if not _representable(x) else x for x in (lo, hi))
        return [{"type": "bound", "entity": entity, "op": lo_op, "value": fmt(lo)},
                {"type": "bound", "entity": entity, "op": hi_op, "value": fmt(hi)}]

    v, mag = fmt(value), abs(value)
    if hedge == "approx":
        return [(f"within 5% of {v}", between(value - mag / 20, value + mag / 20)),
                (f"within 10% of {v}", between(value - mag / 10, value + mag / 10))]
    if hedge == "below":
        return [(f"below {v} by at most 5%", between(value - mag / 20, value, ">=", "<")),
                (f"below {v} by at most 10%", between(value - mag / 10, value, ">=", "<"))]
    if hedge == "above":
        return [(f"above {v} by at most 5%", between(value, value + mag / 20, ">", "<=")),
                (f"above {v} by at most 10%", between(value, value + mag / 10, ">", "<="))]
    exact = (f"exactly {v}", [{"type": "exact", "entity": entity, "value": v}])
    if step > 1 or step.denominator > 1:
        return [exact, (f"{v} at the precision written (within {fmt(step)})",
                        between(value - step, value + step, ">", "<"))]
    return [exact]
