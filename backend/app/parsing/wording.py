"""Checks that a proposed constraint agrees with the words around its number.

Used on language-model output only. Each check can only reject, so the worst outcome is that a
sentence is left for a person to read.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from fractions import Fraction as F

from ..schema.numbers import fmt
from .quantities import QUANTITY, convert, unit_scale

_UP = re.compile(r"(?:\b(?:over|above|more than|greater than|higher than|at least|after|exceed\w*|beyond)|>=?|≥)"
                 r"\s*(?:the|a|about|around)?\s*$", re.I)
_DOWN = re.compile(r"(?:\b(?:under|below|less than|fewer than|lower than|at most|before|up to)|<=?|≤)"
                   r"\s*(?:the|a|about|around)?\s*$", re.I)
_UP_AFTER = re.compile(r"\s*\w*\s*or (?:more|above|over|higher)\b", re.I)
_DOWN_AFTER = re.compile(r"\s*\w*\s*or (?:less|fewer|below|under|lower)\b", re.I)
_NOT = re.compile(r"\b(?:none|no|not|never|neither|nobody|nothing)\b|n['\u2019]t\b", re.I)
SAME = re.compile(r"\b(?:same|equal\w*|ties?|tied|identical|joint\w*|shared?|sharing|level with|match\w*)\b", re.I)
_EXTREME = re.compile(r"\b(?:\w+est|most|least|top\w*|lead\w*|led|max\w*|min\w*|peak\w*|first|last|bottom|"
                      r"than (?:any|all|every)|dominat\w*)\b", re.I)
_BOUNDS = ("bound", "all_bound", "count_threshold", "min_count")


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold())


def _close(a: str, b: str) -> float:
    return SequenceMatcher(None, " ".join(_words(a)), " ".join(_words(b))).ratio()


def linked(surface: str, name: str) -> bool:
    """Whether a phrase visibly refers to a category: a shared word, a shortened word or its initials."""
    small = {"the", "of", "and", "in", "a", "for", "to"}
    said, meant = [w for w in _words(surface) if w not in small], [w for w in _words(name) if w not in small]
    if set(said) & set(meant) or _close(surface, name) >= 0.7:
        return True
    if any(min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)) for a in said for b in meant):
        return True
    initials = "".join(w[0] for w in meant)
    return len(initials) > 1 and any(w.startswith(initials) and len(w) <= len(initials) + 1
                                     for w in [*said, "".join(said)])


def check_category(surface: str, name: str, names: list[str]) -> None:
    """Raises ValueError if the phrase fits another category clearly better, or none that can be seen."""
    mine = _close(surface, name)
    rival = max((n for n in names if n != name), key=lambda n: _close(surface, n), default=None)
    if rival is not None and _close(surface, rival) >= max(0.7, mine + 0.1):
        raise ValueError(f"{surface!r} looks like {rival}, not {name}")
    if not linked(surface, name):
        raise ValueError(f"nothing in the text shows that {surface!r} means {name}")


def at_scale(m: re.Match, unit: str) -> F:
    """The number in chart units: 0.8 on a percentage chart is 80, 7,000,000 on one in thousands is 7,000."""
    v = convert(m, unit)
    if unit == "%" and not m["pct"] and 0 < abs(v) <= 1:
        return v * 100
    scale = unit_scale(unit)
    return v / scale if scale > 1 and not m["scale"] and abs(v) >= scale else v


def rescale(value: str, text: str, unit: str) -> str:
    """The value in chart units, if it was copied (or rounded by up to 10%) from a number written in another scale."""
    try:
        v = F(value)
    except ValueError:
        return value
    pairs = []
    for m in QUANTITY.finditer(text):
        try:
            pairs.append((convert(m, unit), at_scale(m, unit)))
        except ValueError:
            continue
    if not v or any(abs(v - scaled) <= abs(scaled) / 10 for _, scaled in pairs):
        return value
    for raw, scaled in pairs:
        if raw != scaled and abs(v - raw) <= abs(raw) / 10:
            return fmt(v * scaled / raw)
    return value


def _direction(text: str, m: re.Match) -> str:
    before = text[:m.start()]
    way = (">" if _UP.search(before) or _UP_AFTER.match(text, m.end())
           else "<" if _DOWN.search(before) or _DOWN_AFTER.match(text, m.end()) else "")
    clause = re.split(r"[,;:.](?!\d)", before)[-1]
    return {">": "<", "<": ">"}[way] if way and _NOT.search(clause) else way


def check(kind: str, text: str, unit: str, value: str | None, op: str | None) -> None:
    """Raises ValueError if the constraint contradicts the wording of `text`."""
    if kind == "equal" and not SAME.search(text):
        raise ValueError("the sentence does not say that two values are the same")
    if kind in ("unique_extreme", "tied_extreme", "leading_set", "extreme_value") and not _EXTREME.search(text):
        raise ValueError("the sentence does not say that anything is highest or lowest")
    if kind in ("count_threshold", "min_count") and re.search(r"\bbetween\b", text, re.I):
        raise ValueError("a count between two limits cannot be expressed")
    if value is None:
        return
    ways = set()
    for m in QUANTITY.finditer(text):
        try:
            if abs(at_scale(m, unit)) == abs(F(value)):
                ways.add(_direction(text, m))
        except ValueError:
            continue
    if ways and "" not in ways:
        if kind not in _BOUNDS:
            raise ValueError(f"the sentence gives {value} as a limit, not as an exact value")
        if (op or "")[:1] not in ways:
            raise ValueError(f"the sentence puts the limit {value} in the other direction")
