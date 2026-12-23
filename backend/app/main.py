"""FastAPI application. Stateless: nothing submitted is stored."""
from __future__ import annotations

import json
import logging
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import z3
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field, ValidationError
from starlette.exceptions import HTTPException

from .api import export
from .api.datasets import DatasetError, from_csv, from_json, messages, suggest_domain
from .api.images import ImageRejected, sanitize
from .config import APP_VERSION, get_settings
from .parsing.providers import describe
from .parsing.llm import (
    ProviderError, ProviderUnavailable, extract_chart, get_provider, llm_available, parse_with_llm,
)
from .parsing.llm_readings import read_with_llm
from .parsing.offline import OfflineParser
from .parsing.readings import read_offline
from .parsing.review import ReviewError
from .repair.engine import repair
from .schema.models import (
    AuditRequest, AuditResponse, Constraint, Dataset, Domain, Options, ParseResult, Point,
    ReadingSet, RepairResponse, Representation, RobustRequest, RobustResponse, Strict, Task, TaskResult, Verification,
)
from .solvers.audit import InputError, audit, check_inputs, prepare, solve_task, with_ids
from .solvers.robust import robust_audit
from .witnesses.verifier import verify_witness

ROOT = Path(__file__).resolve().parents[2]
log = logging.getLogger("parityproof")
settings = get_settings()

app = FastAPI(
    title="ParityProof API", version=APP_VERSION,
    description="Counterexample-based task answerability checks for accessible chart "
    "representations. Not a WCAG conformance tool.")
app.add_middleware(
    CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST"],
    allow_headers=["content-type"])


# ------------------------------------------------------------------ safety and errors


def error(status: int, code: str, message: str, details: list[str] | None = None) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "details": details or []}}, status)


class BodyLimit:
    """Rejects oversized bodies while they stream, regardless of Content-Length."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        s = get_settings()
        extract = scope["path"] == "/api/chart/extract"
        limit = s.max_image_bytes + 100_000 if extract else s.max_body_bytes
        size, chunks, more = 0, [], True
        while more:
            m = await receive()
            if m["type"] != "http.request":
                return
            size += len(m.get("body", b""))
            if size > limit:
                return await error(
                    413, "payload_too_large", f"The request exceeds {limit} bytes.")(
                        scope, receive, send)
            chunks.append(m.get("body", b""))
            more = m.get("more_body", False)
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": b"".join(chunks), "more_body": False}

        async def headers(message):
            if message["type"] == "http.response.start":
                extra = [(b"x-content-type-options", b"nosniff"),
                         (b"referrer-policy", b"no-referrer"), (b"x-frame-options", b"DENY")]
                if not scope["path"].startswith(("/docs", "/redoc")):
                    extra.append((
                        b"content-security-policy",
                        b"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' "
                        b"data: blob:; object-src 'none'; base-uri 'none'; "
                        b"frame-ancestors 'none'"))
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        await self.inner(scope, replay, headers)


app.add_middleware(BodyLimit)


@app.exception_handler(RequestValidationError)
async def _invalid(_: Request, exc: RequestValidationError):
    details = [
        f"{'.'.join(str(p) for p in e['loc'][1:]) or 'body'}: {e['msg']}"
        for e in exc.errors()[:10]]
    return error(422, "invalid_request", "The request is not valid.", details)


@app.exception_handler(HTTPException)
async def _http(_: Request, exc: HTTPException):
    return error(exc.status_code, "http_error", str(exc.detail))


def _handler(status: int, code: str):
    async def handle(_: Request, exc: Exception):
        return error(status, code, str(exc), getattr(exc, "details", None))
    return handle


class Busy(Exception):
    pass


for kind, status, code in (
    (InputError, 422, "invalid_input"), (ReviewError, 422, "invalid_review"),
    (DatasetError, 422, "invalid_dataset"), (ImageRejected, 422, "invalid_image"),
    (ProviderUnavailable, 503, "provider_unavailable"), (ProviderError, 502, "provider_error"),
    (Busy, 503, "busy"),
):
    app.add_exception_handler(kind, _handler(status, code))


@app.exception_handler(Exception)
async def _unexpected(_: Request, exc: Exception):
    log.exception("unhandled error", exc_info=exc)
    return error(500, "internal_error", "An unexpected error occurred.")


_slots = threading.BoundedSemaphore(settings.max_concurrent_solves)


@contextmanager
def solver_slot():
    if not _slots.acquire(timeout=30):
        raise Busy("The solver is busy. Try again shortly.")
    try:
        yield
    finally:
        _slots.release()


# ---------------------------------------------------------------------------- endpoints


class ValidateRequest(Strict):
    format: Literal["csv", "json"]
    content: str = Field(min_length=1, max_length=500_000)
    title: str = Field(default="", max_length=200)
    unit: str = Field(default="", max_length=40)
    chart_type: Literal["", "bar", "line"] = ""


class ValidateResponse(Strict):
    dataset: Dataset
    suggested_domain: Domain
    note: str = "The suggested domain is only a starting point. Confirm it reflects valid values."


@app.post("/api/datasets/validate")
def validate_dataset(req: ValidateRequest) -> ValidateResponse:
    meta = {"title": req.title, "unit": req.unit, "chart_type": req.chart_type}
    ds = (from_csv if req.format == "csv" else from_json)(req.content, meta)
    return ValidateResponse(dataset=ds, suggested_domain=suggest_domain(ds))


class ExtractResponse(Strict):
    dataset: Dataset
    suggested_domain: Domain
    model: str
    notes: str
    warning: str = "These values were read from an image by a model. Check every value."


@app.post("/api/chart/extract")
def extract(
    image: UploadFile = File(...), consent_external: bool = Form(False)
) -> ExtractResponse:
    data, media = sanitize(image.file.read(settings.max_image_bytes + 1), settings.max_image_bytes)
    provider = get_provider(get_settings())
    if not consent_external:
        raise InputError("Consent is required before the image is sent to an external model.")
    raw, model = extract_chart(data, media, provider)
    if not raw.get("readable") or raw.get("chart_type") not in ("bar", "line"):
        raise ProviderError("The chart could not be read reliably. Enter the data manually.")
    try:
        ds = Dataset(
            title=str(raw["title"])[:200] or "Untitled chart", chart_type=raw["chart_type"],
            unit=str(raw["unit"])[:40], category_label=str(raw["category_label"])[:60] or "Category",
            points=raw["points"], provenance="image", confirmed=False)
    except (ValidationError, KeyError, TypeError) as exc:
        raise ProviderError("The extracted data were not valid. Enter the data manually.") from exc
    return ExtractResponse(
        dataset=ds, suggested_domain=suggest_domain(ds), model=model,
        notes=str(raw.get("notes", ""))[:1000])


class ParseRequest(Strict):
    dataset: Dataset
    representation: Representation
    method: Literal["offline", "llm"] = "offline"
    consent_external: bool = False


@app.post("/api/constraints/parse")
def parse(req: ParseRequest) -> ParseResult:
    if req.method == "offline":
        return OfflineParser(req.dataset).parse(req.representation)
    provider = get_provider(get_settings())
    if not req.consent_external:
        raise InputError("Consent is required before text is sent to an external model.")
    return parse_with_llm(req.dataset, req.representation, provider)


@app.post("/api/interpretations")
def interpret(req: ParseRequest) -> ReadingSet:
    if req.method == "offline":
        return read_offline(req.dataset, req.representation)
    provider = get_provider(get_settings())
    if not req.consent_external:
        raise InputError("Consent is required before text is sent to an external model.")
    return read_with_llm(req.dataset, req.representation, provider)


@app.post("/api/robust")
def run_robust(req: RobustRequest) -> RobustResponse:
    with solver_slot():
        return robust_audit(req)


@app.post("/api/robust/record")
def robust_record(req: RobustRequest) -> dict:
    """Recomputed here, so a downloaded record cannot contain client-supplied results."""
    with solver_slot():
        return export.robust_record(req, robust_audit(req))


@app.post("/api/audit")
def run_audit(req: AuditRequest) -> AuditResponse:
    with solver_slot():
        return audit(req)


class WitnessRequest(Strict):
    dataset: Dataset
    domain: Domain
    representation: Representation
    task: Task
    options: Options = Field(default_factory=Options)
    parse: ParseResult | None = None


@app.post("/api/witness")
def find_witness(req: WitnessRequest) -> TaskResult:
    full = AuditRequest(**{**{k: getattr(req, k) for k in (
        "dataset", "domain", "representation", "options", "parse")}, "tasks": [req.task]})
    with solver_slot():
        return solve_task(
            req.dataset, req.domain, prepare(full), with_ids(full.tasks)[0], req.options)


@app.post("/api/repair")
def run_repair(req: AuditRequest) -> RepairResponse:
    with solver_slot():
        return repair(req)


class VerifyRequest(Strict):
    dataset: Dataset
    domain: Domain
    constraints: list[Constraint] = Field(max_length=200)
    task: Task
    witness: list[Point] = Field(min_length=2, max_length=30)
    tolerance: str = "0"
    claimed_l1: str | None = None


@app.post("/api/verify")
def verify(req: VerifyRequest) -> Verification:
    check_inputs(req.dataset, req.domain, [req.task])
    names = set(req.dataset.names)
    for c in req.constraints:
        if set(c.entities_used()) - names:
            raise InputError("A constraint refers to an unknown category.")
    try:
        tol = Options(tolerance=req.tolerance).tolerance
        l1 = None if req.claimed_l1 is None else Options(tolerance=req.claimed_l1).tolerance
    except ValidationError as exc:
        raise DatasetError("A number is not valid.", messages(exc)) from exc
    return verify_witness(
        req.dataset, req.domain, req.constraints, req.task, req.witness, tol, l1)


class ExportResponse(Strict):
    html_table: str
    description: str
    record: dict
    source_csv: str
    counterexamples_csv: str


@app.post("/api/export")
def run_export(req: AuditRequest) -> ExportResponse:
    """Recomputes the audit so an exported record cannot contain client-supplied results."""
    with solver_slot():
        a = audit(req)
        fix = None if all(r.status == "DETERMINED" for r in a.results) else repair(req)
    return ExportResponse(
        html_table=export.html_table(a.dataset), description=export.description(a, fix),
        record=export.record(a, fix), source_csv=export.source_csv(a.dataset),
        counterexamples_csv=export.witness_csv(a))


@app.get("/api/examples")
def examples() -> list[dict]:
    return json.loads((ROOT / "examples" / "scenarios.json").read_text("utf-8"))


@app.get("/api/benchmark/results")
def benchmark_results():
    path = Path(settings.benchmark_results or ROOT / "benchmark" / "results" / "summary.json")
    if not path.is_file():
        return error(404, "not_available",
                     "No saved benchmark results. Run scripts/run_benchmark.sh to create them.")
    out = json.loads(path.read_text("utf-8"))
    external = path.with_name("vistext.json")
    out["external"] = json.loads(external.read_text("utf-8")) if external.is_file() else None
    real = path.parents[1] / "real" / "results.json"
    out["real"] = json.loads(real.read_text("utf-8")) if real.is_file() else None
    live = real.with_name("results_llm.json")  # the same captions read by a language model, run later
    out["live"] = json.loads(live.read_text("utf-8")) if live.is_file() else None
    return out


@app.get("/api/health")
def health() -> dict:
    s = get_settings()
    return {
        "status": "ok", "version": APP_VERSION, "solver": f"Z3 {z3.get_version_string()}",
        "offline_parser": "available",
        "language_model": {
            "available": llm_available(s), "provider": s.llm_provider,
            "model": s.llm_model if llm_available(s) else None, **describe(s)}}


_static = Path(settings.static_dir) if settings.static_dir else ROOT / "frontend" / "dist"
if _static.is_dir():
    app.mount("/", StaticFiles(directory=_static, html=True), name="frontend")
