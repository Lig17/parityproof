"""LLM-only baselines (3 and 4). Run only with --with-llm and configured credentials."""
from __future__ import annotations

import json

from app.parsing.llm import _obj

REVIEW = """You review chart accessibility text. Given the source data, allowed values, the text and \
one question, decide whether a reader who has ONLY the text and allowed values can determine the \
answer: answerable, ambiguous, or contradictory (the text states something false about the data)."""
QA = """Answer the question using ONLY the accessible text and allowed values. If the text does not \
determine one answer, set abstain=true."""
LABEL = _obj({"label": {"type": "string", "enum": ["answerable", "ambiguous", "contradictory"]}})
ANSWER = _obj({"abstain": {"type": "boolean"}, "answer": {"type": "string"}})


def _ask(provider, system, payload, schema):
    return provider.complete(system, [{"type": "text", "text": json.dumps(payload)}], schema)[0]


def review(case, question, provider) -> str:
    keys = ("dataset", "domain", "representation")
    return _ask(provider, REVIEW, {k: case[k] for k in keys} | {"question": question}, LABEL)["label"]


def answer(case, question, provider) -> str:
    """Abstention maps to `ambiguous`; this baseline sees no source data, so it cannot find falsehoods."""
    payload = {
        "categories": [p["name"] for p in case["dataset"]["points"]],
        "domain": case["domain"], "representation": case["representation"], "question": question}
    return "ambiguous" if _ask(provider, QA, payload, ANSWER)["abstain"] else "answerable"
