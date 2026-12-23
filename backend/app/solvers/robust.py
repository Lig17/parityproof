"""Answerability under every admissible interpretation, never by majority vote."""
from __future__ import annotations

import time
from collections import Counter
from itertools import product
from math import prod

import z3

from ..config import APP_VERSION
from ..parsing.offline import OfflineParser
from ..parsing.readings import read_offline, table_sentences
from ..parsing.review import ReviewError
from ..schema.models import (
    MAX_COMBINATIONS, Dataset, InterpretationResult, ParseResult, ReadingSet, Representation,
    RobustRequest, RobustResponse, RobustTaskResult, SentenceReadings, Span, TaskResult,
)
from ..validation.evaluator import answer, question
from .audit import LIMITATIONS, check_inputs, solve_task, with_ids

BUDGET_SECONDS = 45  # whole request, so many readings cannot hold a solver slot for long
ROBUST_LIMITS = [
    "The listed interpretations may not include every meaning a reader could take from the text.",
    "Agreement between interpretations is not evidence that any one of them is correct.",
    *LIMITATIONS,
]


def review_readings(ds: Dataset, rep: Representation, rs: ReadingSet) -> ReadingSet:
    """Re-validate a set that a client may have edited, and restore any text it dropped."""
    rs = rs.model_copy(deep=True)
    names = set(ds.names)
    for s in rs.sentences:
        if s.span.source == "repair" or rep.get(s.span.source)[s.span.start:s.span.end] != s.span.text:
            raise ReviewError(f"source span {s.span.text[:60]!r} does not match the accessible text")
        for r in s.readings:
            for c in r.constraints:
                if c.span != s.span:
                    raise ReviewError("a constraint is attached to the wrong sentence")
                if unknown := [e for e in c.entities_used() if e not in names]:
                    raise ReviewError(f"constraint refers to unknown categories: {unknown}")
                if c.type == "trend" and not ds.ordered:
                    raise ReviewError("a trend constraint needs a line chart with an ordered axis")
    genuine = {
        (c.origin, c.span.source, c.span.start, c.key())
        for s in read_offline(ds, rep).sentences for r in s.readings for c in r.constraints}
    for s in rs.sentences:
        for r in s.readings:
            for c in r.constraints:
                if c.origin in ("offline_parser", "table_reader") and (
                    c.origin, c.span.source, c.span.start, c.key()) not in genuine:
                    c.origin = "user"
    have = {(s.span.source, s.span.start, s.span.end) for s in rs.sentences}
    tok = OfflineParser(ds)
    need = [Span(source=src, start=s.start, end=s.end, text=s.text)
            for src in ("alt_text", "long_description") for s in tok.sentences(rep.get(src))]
    need += [s.span for s in table_sentences(ds, rep)]
    for sp in need:
        if (sp.source, sp.start, sp.end) not in have:
            rs.sentences.append(SentenceReadings(
                span=sp, reason="not_covered", detail="This text was not interpreted."))
    return rs


def interpretations(rs: ReadingSet) -> tuple[list[tuple[list[int], list[str], list]], int]:
    """Cartesian product of sentence readings. Returns (combinations, total number)."""
    active = [s for s in rs.sentences if s.readings and not s.dismissed]
    total = prod(len(s.readings) for s in active)
    if total > MAX_COMBINATIONS:
        return [], total
    out = []
    for pick in product(*[range(len(s.readings)) for s in active]):
        cons = [c for s, i in zip(active, pick) for c in s.readings[i].constraints]
        open_choices = [(i, s.readings[i].label) for s, i in zip(active, pick) if len(s.readings) > 1]
        cons = [c.model_copy(update={"id": f"c{n}"}) for n, c in enumerate(cons, 1)]
        out.append(([i for i, _ in open_choices], [label for _, label in open_choices], cons))
    return out, total


def combine(statuses: list[str], complete: bool) -> tuple[str, str]:
    """Finding for a set of per-interpretation statuses. Unread text blocks any full verdict."""
    kinds = set(statuses)
    if not kinds or "UNVERIFIED" in kinds:
        return "UNVERIFIED", "At least one interpretation could not be decided."
    if kinds == {"CONTRADICTED"}:
        return "ROBUSTLY_CONTRADICTED", "Every interpretation makes a statement that is false for the source data."
    if len(kinds) > 1:
        return "INTERPRETATION_DEPENDENT", "The verdict changes with how the text is read, so none is given."
    if kinds == {"DETERMINED"}:
        if complete:
            return "ROBUSTLY_DETERMINED", "Every listed interpretation fixes the same answer."
        return ("CONDITIONALLY_DETERMINED",
                "The interpreted statements already fix the answer under every listed interpretation. "
                "Some text was not interpreted and could still be false.")
    if complete:
        return "ROBUSTLY_AMBIGUOUS", "Every listed interpretation leaves the answer open."
    return "UNVERIFIED", "The interpreted statements leave the answer open, but some text was not interpreted."


def robust_task(ds, dom, rs: ReadingSet, combos, total, task, options, deadline) -> RobustTaskResult:
    a0 = answer(task, ds.values(), ds.unit)
    base = dict(task=task, question=question(task, ds), original_answer=a0)
    unread = [s for s in rs.sentences if not s.readings and not s.descriptive and not s.dismissed]
    reasons = [f"Not interpreted ({s.reason}): \u201c{s.span.text}\u201d" for s in unread]
    machine = any(c.origin == "llm_parser" for s in rs.sentences for r in s.readings for c in r.constraints)
    if machine and not rs.confirmed:
        return RobustTaskResult(**base, finding="UNVERIFIED",
                                explanation="Language-model interpretations have not been reviewed.", reasons=reasons)
    if not combos:
        return RobustTaskResult(
            **base, finding="UNVERIFIED",
            explanation=f"There are {total} combinations of readings, above the limit of {MAX_COMBINATIONS}.",
            reasons=reasons)
    results: list[InterpretationResult] = []
    cache: dict[tuple, TaskResult] = {}
    for n, (choices, labels, cons) in enumerate(combos, 1):
        key = tuple(sorted(c.key() for c in cons))
        if key not in cache:
            if time.monotonic() > deadline:
                return RobustTaskResult(
                    **base, finding="UNVERIFIED", reasons=reasons,
                    explanation=f"The {BUDGET_SECONDS}-second budget ended before every interpretation was checked.")
            cache[key] = solve_task(
                ds, dom, ParseResult(method=rs.method, constraints=cons, confirmed=True), task, options)
        results.append(InterpretationResult(
            id=f"i{n}", choices=choices, labels=labels, constraints=cons, result=cache[key]))
    statuses = [r.result.status for r in results]
    finding, why = combine(statuses, complete=not unread)
    # Determined under a reading means q(X) = q(D) for all its datasets, so answers must coincide.
    fixed = {r.result.original_answer.model_dump_json() for r in results if r.result.status == "DETERMINED"}
    if finding.endswith("DETERMINED") and len(fixed) != 1:
        finding, why = "UNVERIFIED", "Interpretations fixed different answers."
    return RobustTaskResult(**base, finding=finding, explanation=why, reasons=reasons,
                            interpretations=results, agreement=dict(Counter(statuses)))


def robust_audit(req: RobustRequest) -> RobustResponse:
    check_inputs(req.dataset, req.domain, req.tasks)
    rs = (read_offline(req.dataset, req.representation) if req.readings is None
          else review_readings(req.dataset, req.representation, req.readings))
    combos, total = interpretations(rs)
    deadline = time.monotonic() + BUDGET_SECONDS
    return RobustResponse(
        audit_version=APP_VERSION, solver=f"Z3 {z3.get_version_string()}", readings=rs, combinations=total,
        results=[robust_task(req.dataset, req.domain, rs, combos, total, t, req.options, deadline)
                 for t in with_ids(req.tasks)],
        limitations=ROBUST_LIMITS)
