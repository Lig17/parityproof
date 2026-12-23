"""Four-way decision procedure: DETERMINED, AMBIGUOUS, CONTRADICTED or UNVERIFIED."""
from __future__ import annotations

import time
from fractions import Fraction as F

import z3

from ..config import APP_VERSION, get_settings
from ..parsing.offline import OfflineParser
from ..parsing.review import review
from ..schema.models import (
    AuditRequest, AuditResponse, Dataset, Domain, Options, ParseResult, Point, TaskResult, Witness,
    domain_errors,
)
from ..schema.numbers import fmt
from ..validation.evaluator import answer, holds, question
from ..witnesses.verifier import verify_witness
from .engine import Search

LIMITATIONS = [
    "Results hold for the modelled constraints and the declared value domain, not for every "
    "possible reading of the text.",
    "DETERMINED means Z3 found no answer-changing dataset. It relies on correct parsing and on "
    "Z3 itself, and is not independently re-proved.",
    "This is a task-specific information check. It is not a WCAG conformance result and does not "
    "replace testing with blind and low-vision people.",
]


class InputError(ValueError):
    """The request is well-formed but cannot be audited."""


def check_inputs(dataset: Dataset, domain: Domain, tasks: list) -> None:
    if not dataset.confirmed:
        raise InputError(
            "The source data were extracted from an image and have not been confirmed by a person.")
    if errors := domain_errors(dataset, domain):
        raise InputError("Source data are outside the declared domain: " + "; ".join(errors))
    names = set(dataset.names)
    for t in tasks:
        for key in ("entity", "left", "right"):
            v = getattr(t, key, None)
            if v is not None and v not in names:
                raise InputError(f"task refers to unknown category {v!r}")
        if t.type == "trend" and not dataset.ordered:
            raise InputError("trend tasks need a line chart, whose categories are ordered")


def timeout_of(options: Options) -> int:
    s = get_settings()
    return min(options.timeout_ms or s.solver_timeout_ms, s.max_solver_timeout_ms)


def solve_task(
    dataset: Dataset, domain: Domain, parsed: ParseResult, task, options: Options
) -> TaskResult:
    began = time.perf_counter()
    original = dataset.values()
    a0 = answer(task, original, dataset.unit)

    def result(status, solver_status, explanation, **kw) -> TaskResult:
        return TaskResult(
            task=task, question=question(task, dataset), status=status,
            solver_status=solver_status, original_answer=a0, explanation=explanation,
            elapsed_ms=round((time.perf_counter() - began) * 1000, 2), **kw)

    violated = [c for c in parsed.constraints if not holds(c, original)]
    if violated:
        return result(
            "CONTRADICTED", "not_run",
            f"{len(violated)} statement(s) in the accessible content are false for the source data.",
            violated=violated)

    reasons = [f"Unresolved text ({u.reason}): \u201c{u.span.text}\u201d" for u in parsed.unresolved]
    if any(c.origin == "llm_parser" for c in parsed.constraints) and not parsed.confirmed:
        reasons.append("Language-model constraints have not been reviewed and confirmed.")
    if reasons:
        return result(
            "UNVERIFIED", "not_run",
            "No conclusion: part of the accessible content has not been reliably interpreted.",
            reasons=reasons)

    out = Search(dataset, domain, parsed.constraints, timeout_of(options)).run(
        task, F(options.tolerance), options.prefer_unique_alternative)
    if out.status == "unknown":
        return result(
            "UNVERIFIED", "unknown", "No conclusion: the solver did not finish.",
            reasons=[f"Solver returned unknown ({out.reason})."], solver_checks=out.checks)
    if out.status == "unsat":
        return result(
            "DETERMINED", "unsat",
            "No dataset in the declared domain satisfies the accessible content and gives a "
            "different answer.", solver_checks=out.checks)

    points = [Point(name=n, value=fmt(v)) for n, v in zip(dataset.names, out.values)]
    check = verify_witness(
        dataset, domain, parsed.constraints, task, points, options.tolerance, fmt(out.l1))
    if not check.valid:  # never report a witness that fails the independent check
        failed = [c.name for c in check.checks if not c.passed]
        return result(
            "UNVERIFIED", "sat", "The solver's candidate failed independent verification.",
            reasons=[f"Failed checks: {failed}"], solver_checks=out.checks)
    values = {p.name: F(p.value) for p in points}
    witness = Witness(
        values=points,
        changed=[n for n in dataset.names if values[n] != original[n]],
        l1_distance=fmt(out.l1),
        minimality="proven" if out.minimal else "not_established",
        minimality_scope=(
            "among alternatives with a single, untied answer" if out.unique_scope
            else "among all answer-changing alternatives"),
        l1_lower_bound=fmt(out.lower_bound),
        tie_break="complete" if out.tie_break_complete else "incomplete",
        answer=answer(task, values, dataset.unit),
        verification=check)
    return result(
        "AMBIGUOUS", "sat",
        "A different dataset satisfies every accessible statement but gives a different answer.",
        witness=witness, solver_checks=out.checks)


def with_ids(tasks: list) -> list:
    return [t.model_copy(update={"id": f"t{i}"}) for i, t in enumerate(tasks, 1)]


def prepare(req: AuditRequest) -> ParseResult:
    check_inputs(req.dataset, req.domain, req.tasks)
    if req.parse is None:
        return OfflineParser(req.dataset).parse(req.representation)
    if req.parse.method == "gold":
        raise InputError("parse method 'gold' is reserved for benchmark ablations")
    return review(req.dataset, req.representation, req.parse)


def audit(req: AuditRequest) -> AuditResponse:
    parsed = prepare(req)
    results = [
        solve_task(req.dataset, req.domain, parsed, t, req.options) for t in with_ids(req.tasks)]
    return AuditResponse(
        audit_version=APP_VERSION, solver=f"Z3 {z3.get_version_string()}", parse=parsed,
        dataset=req.dataset, domain=req.domain, representation=req.representation,
        options=req.options, results=results, limitations=LIMITATIONS)
