"""Non-LLM baselines. Each returns answerable | ambiguous | contradictory | abstain."""
from __future__ import annotations

import re

KEYWORDS = {
    "maximum": r"\b(most|highest|largest|greatest|maximum|top|tops|peak)\b",
    "minimum": r"\b(least|fewest|lowest|smallest|minimum|bottom)\b",
    "trend": r"\b(increase\w*|decrease\w*|rise|fall|constant|trend)\b",
}


def text_of(case) -> str:
    return " ".join(case["representation"].values()).strip()


def presence(case) -> str:
    """1. Alt text exists, therefore accessible: the check automated tools commonly make."""
    return "answerable" if text_of(case) else "ambiguous"


def keywords(case) -> str:
    """2. Does the text mention what the question is about?"""
    text, t = text_of(case), case["task"]
    if t["type"] in KEYWORDS:
        hit = re.search(KEYWORDS[t["type"]], text, re.I)
    else:
        names = [t[k] for k in ("entity", "left", "right") if k in t]
        hit = all(n in text for n in names) and re.search(r"\d|more|less|higher|lower|equal", text)
    return "answerable" if hit else "ambiguous"


def direct(case, parsed, holds, values) -> str:
    """5. Parser-only ablation: truth-checks each statement, then answers only by direct lookup.

    Identical parser and contradiction test to the full system; it only lacks the solver.
    """
    if any(not holds(c, values) for c in parsed.constraints):
        return "contradictory"
    if parsed.unresolved:
        return "abstain"
    t, cs = case["task"], parsed.constraints
    exact = {c.entity for c in cs if c.type == "exact"}
    kind = t["type"]
    if len(exact) == len(values):
        return "answerable"
    if kind == "lookup":
        ok = t["entity"] in exact
    elif kind in ("maximum", "minimum"):
        ok = any(c.type in ("unique_extreme", "tied_extreme") and c.kind == kind[:3] for c in cs)
    elif kind == "trend":
        ok = any(c.type == "trend" and c.direction in ("increasing", "decreasing", "constant") for c in cs)
    elif kind == "threshold":
        ok = t["entity"] in exact or any(
            c.type == "bound" and c.entity == t["entity"] and c.op == t["op"] and c.value == t["value"] for c in cs)
    else:
        pair = {t["left"], t["right"]}
        ok = pair <= exact or any(
            c.type in (("difference", "equal", "compare") if kind == "ordering" else ("difference", "equal"))
            and {c.left, c.right} == pair and not getattr(c, "absolute", False)
            and getattr(c, "op", ">") in "<>" for c in cs)
    return "answerable" if ok else "ambiguous"
