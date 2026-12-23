"""Score every available system on the held-out real captions.

  .venv/bin/python benchmark/real/run.py                       offline systems (about a minute)
  .venv/bin/python benchmark/real/run.py --estimate            cost of the model systems; no calls
  .venv/bin/python benchmark/real/run.py --with-llm --budget-usd 5 --limit 5     a small pilot
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from fractions import Fraction as F
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
from app.config import APP_VERSION, get_settings  # noqa: E402
from app.parsing import llm, llm_readings  # noqa: E402
from app.parsing.llm_support import BudgetExceeded, Ledger, price_of  # noqa: E402
from app.parsing.offline import OfflineParser  # noqa: E402
from app.parsing.readings import read_offline  # noqa: E402
from app.repair.engine import repair  # noqa: E402
from app.schema.models import AuditRequest, ParseResult, Representation, RobustRequest  # noqa: E402
from app.schema.numbers import fmt  # noqa: E402
from app.solvers.audit import audit  # noqa: E402
from app.solvers.robust import robust_audit  # noqa: E402
from benchmark.baselines import simple  # noqa: E402
from benchmark.real.cases import cases  # noqa: E402
from benchmark.real.annotations import CLAIMS  # noqa: E402
from benchmark.real.model_systems import (  # noqa: E402
    FIRST, KINDS, QA_SCHEMA, QA_SYSTEM, SYSTEMS, measure, qa_content, repair_ok, robust_witnesses, run_system, first_only, tally, verdict, witness_ok,
)
from benchmark.vistext_data import DIR  # noqa: E402
from benchmark.real.select_sample import hashes  # noqa: E402

HERE = Path(__file__).parent
LEDGER = DIR / "pilot" / "spending.json"  # one total for every paid script, so --budget-usd is an overall limit
WORDS = {"answerable": "determined", "ambiguous": "ambiguous", "contradictory": "contradicted"}


def to_app(claim, names, span) -> list[dict]:
    """Translate one annotated claim into production constraints."""
    t = claim[0]
    base = {"span": span, "origin": "user"}

    def bound(i, op, v):
        kind = {"type": "exact"} if op == "=" else {"type": "bound", "op": op}
        return base | kind | {"entity": names[i], "value": fmt(F(v))}
    if t == "top":
        if len(claim) == 3:
            return [base | {"type": "unique_extreme", "kind": claim[1], "entity": names[claim[2]]}]
        return [base | {"type": "leading_set", "kind": claim[1], "entities": [names[i] for i in claim[2:]]}]
    if t == "tie":
        return [base | {"type": "tied_extreme", "kind": claim[1], "entities": [names[i] for i in claim[2:]]}]
    if t == "rank":
        return [base | {"type": "rank", "kind": claim[1], "rank": claim[2], "entity": names[claim[3]]}]
    if t == "b":
        return [bound(*claim[1:])]
    if t in ("ap", "pr"):
        v = F(claim[2])
        d, ops = (abs(v) / 10, (">=", "<=")) if t == "ap" else (F(claim[3]), (">", "<"))
        return [bound(claim[1], ops[0], v - d), bound(claim[1], ops[1], v + d)]
    if t == "all":
        return [base | {"type": "all_bound", "op": claim[1], "value": fmt(F(claim[2]))}]
    if t in ("cnt", "cge"):
        kind = "count_threshold" if t == "cnt" else "min_count"
        return [base | {"type": kind, "count": claim[1], "op": claim[2], "value": fmt(F(claim[3]))}]
    if t == "seq":
        word = "increasing" if claim[1] == "<" else "decreasing"
        return [base | {"type": "sequence_trend", "direction": word, "entities": [names[i] for i in claim[2:]]}]
    if claim[2] == "=":
        return [base | {"type": "equal", "left": names[claim[1]], "right": names[claim[3]]}]
    return [base | {"type": "compare", "left": names[claim[1]], "op": claim[2], "right": names[claim[3]]}]


def gold_parse(case) -> ParseResult:
    """The annotation as a user-confirmed parse. X claims stay unresolved."""
    ds, out = case["dataset"], {"constraints": [], "unresolved": [], "descriptive": []}
    for n, s in enumerate(OfflineParser(ds).sentences(case["caption"])):
        span = {"source": "alt_text", "start": s.start, "end": s.end, "text": s.text}
        claims = CLAIMS[case["id"]].get(n, [])
        if not claims:
            out["descriptive"].append(span)
        for c in claims:
            if c[0] in ("X", "XF"):
                out["unresolved"].append({"span": span, "reason": "unsupported_semantics"})
            else:
                out["constraints"] += to_app(c, ds.names, span)
    return ParseResult(method="offline", confirmed=True, **out)


def key(constraints) -> tuple:
    return tuple(sorted({c.key() for c in constraints}))


def evaluate(case) -> dict:
    ds, rep = case["dataset"], Representation(alt_text=case["caption"])
    common = dict(dataset=ds, domain=case["domain"], representation=rep, tasks=case["tasks"])
    row = {"id": case["id"], "labels": case["labels"], "pred": {}, "ms": {}, "sentences": []}

    def timed(name, fn):
        t = time.perf_counter()
        out = fn()
        row["ms"][name] = (time.perf_counter() - t) * 1000
        return out

    fake = [{"representation": {"alt_text": case["caption"]}, "task": t} for t in case["tasks"]]
    row["pred"]["presence"] = [WORDS[simple.presence(c)] for c in fake]
    row["pred"]["keywords"] = [WORDS[simple.keywords(c)] for c in fake]
    strict = timed("strict", lambda: audit(AuditRequest(**common)))
    row["pred"]["strict"] = [verdict(r.status) for r in strict.results]
    readings = read_offline(ds, rep)
    robust = timed("multi", lambda: robust_audit(RobustRequest(**common)))
    row["pred"]["multi"] = [verdict(r.finding) for r in robust.results]
    row["conditional"] = [r.finding == "CONDITIONALLY_DETERMINED" for r in robust.results]
    row["dependent"] = [r.finding == "INTERPRETATION_DEPENDENT" for r in robust.results]
    single = readings.model_copy(deep=True)
    for s in single.sentences:
        s.readings = s.readings[:1]
    out = timed("single", lambda: robust_audit(RobustRequest(**common, readings=single)))
    row["pred"]["single"] = [verdict(r.finding) for r in out.results]

    # Production solver on the annotated claims: measures the solver, not reading ability.
    parse = gold_parse(case)
    formal = [c for c in case["claims"] if c[0] not in ("X", "XF")]
    res = timed("annotated", lambda: audit(AuditRequest(**common, parse=parse)))
    row["pred"]["annotated"] = [verdict(r.status) for r in res.results]
    row["has_x"] = len(formal) != len(case["claims"])
    row["witnesses"] = [witness_ok(case, k, r.witness.values) for k, r in enumerate(res.results) if r.witness]
    row["system_witnesses"] = {
        "strict": [witness_ok(case, k, r.witness.values) for k, r in enumerate(strict.results) if r.witness],
        "single": robust_witnesses(case, out.results), "multi": robust_witnesses(case, robust.results)}
    if "ambiguous" in row["pred"]["annotated"]:
        fix = timed("repair", lambda: repair(AuditRequest(**common, parse=parse)))
        row["repair"] = fix.status
        row["repair_valid"] = repair_ok(case, fix) if fix.status == "repaired" else None

    strict_by = {}
    for c in strict.parse.constraints:
        strict_by.setdefault(c.span.start, []).append(c)
    for n, s in enumerate(readings.sentences):
        claims = CLAIMS[case["id"]].get(n, [])
        inside = [c for c in claims if c[0] not in ("X", "XF")]
        gold = key([c for c in parse.constraints if c.span.start == s.span.start])
        keys = [key(r.constraints) for r in s.readings]
        mine = strict_by.get(s.span.start)
        row["sentences"].append({
            "claims": bool(claims), "expressible": bool(claims) and len(inside) == len(claims),
            "read": bool(keys), "first": bool(keys) and keys[0] == gold, "any": gold in keys,
            "strict_read": bool(mine), "strict_ok": bool(mine) and key(mine) == gold})
    return row


def summarise(rows, name) -> dict:
    groups = [[(g, p) for g, p in zip(r["labels"], r["pred"][name]) if g != "unclear"] for r in rows if name in r["pred"]]
    pairs = [p for g in groups for p in g]
    base, rng = measure(pairs), np.random.default_rng(20261223)
    draws = [measure([p for i in rng.integers(0, len(groups), len(groups)) for p in groups[i]]) for _ in range(1000)]
    out = {}
    for k, v in base.items():
        vals = [d[k] for d in draws if d[k] is not None]
        ci = [round(float(q), 6) for q in np.percentile(vals, [2.5, 97.5])] if vals else None
        out[k] = {"value": None if v is None else round(v, 6), "ci95": ci}
    out["counts"] = {
        "scored": len(pairs), "answered": sum(p != "abstain" for _, p in pairs),
        "answered_wrong": sum(p not in ("abstain", g) for g, p in pairs),
        "false_assurance": sum(p == "determined" != g for g, p in pairs)}
    out["determined_on_unclear_tasks"] = sum(
        g == "unclear" and p == "determined" for r in rows if name in r["pred"]
        for g, p in zip(r["labels"], r["pred"][name]))
    return out


# ------------------------------------------------------------------------- model systems


def requests_for(case) -> list[tuple]:
    ds, rep = case["dataset"], Representation(alt_text=case["caption"])
    single = [{"type": "text", "text": json.dumps({
        "category_names_in_axis_order": ds.names, "unit": ds.unit, "axis_is_ordered": ds.ordered,
        "description": {"alt_text": case["caption"], "long_description": ""}})}]
    multi = llm_readings.request_content(ds, llm_readings.split(ds, rep))
    return [("llm_qa", QA_SYSTEM, qa_content(case), QA_SCHEMA, 600),
            ("llm_single", llm.PARSE_SYSTEM, single, llm.PARSE_SCHEMA, 1500),
            ("llm_multi", llm_readings.READINGS_SYSTEM, multi, llm_readings.READINGS_SCHEMA, 2500)]


def reader_hashes() -> dict:
    frozen = json.loads((HERE / "llm_freeze.json").read_text("utf-8"))["sha256"]
    return {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in frozen}


def reader_changes() -> list[str]:
    """Model-reader files that differ from the versions frozen after the development pilot."""
    frozen = json.loads((HERE / "llm_freeze.json").read_text("utf-8"))["sha256"]
    return [f for f, h in reader_hashes().items() if h != frozen[f]]


def estimate(data, model) -> dict:
    """A hard ceiling, and a planning figure built on stated assumptions. Nothing is sent."""
    out = {"model": model, "captions": len(data), "calls": 0, "planning_usd": 0.0, "ceiling_usd": 0.0,
           "assumptions": "Planning figure: 4 bytes per input token and 600/1500/2500 output tokens (thinking "
           "included) per QA/single/multi call; neither is measured. Ceiling: 1 byte per token, the full "
           "16,000-token output limit, and one resend of every call."}
    if price_of(model) is None:
        sys.exit(f"No price is recorded for {model}.")
    cost_in, cost_out = price_of(model)
    for case in data:
        for _, system, content, schema, reply in requests_for(case):
            size = len(system) + len(json.dumps(schema)) + len(content[0]["text"].encode())
            out["calls"] += 1
            out["planning_usd"] += (size / 4 * cost_in + reply * cost_out) / 1e6
            out["ceiling_usd"] += 2 * Ledger.ceiling(model, system, content, schema, 16000)
    return {**out, "planning_usd": round(out["planning_usd"], 2), "ceiling_usd": round(out["ceiling_usd"], 2)}


def run_llm(data, rows, provider) -> tuple[list, str]:
    """Adds model predictions case by case. Returns the finished results and why the run stopped, if it did."""
    # Each answer is saved with its time and cost, so a stopped run continues where it was.
    key = hashlib.sha256(json.dumps([provider.model, reader_hashes()], sort_keys=True).encode()).hexdigest()[:12]
    path = LEDGER.parent / f"heldout_{key}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    saved: dict = {}
    for line in path.read_text("utf-8").splitlines() if path.exists() else []:
        item = json.loads(line)
        saved[item["id"], item["system"]] = item["result"]
    done, note, size = [], "", 10  # one system at a time within a block: a local model then keeps its prompt loaded
    for at in range(0, len(data), size):
        block = data[at: at + size]
        try:
            for name in SYSTEMS:
                for case in block:
                    if (case["id"], name) in saved:
                        continue
                    saved[case["id"], name] = got = run_system(case, provider, name)
                    with path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps({"id": case["id"], "system": name, "result": got}) + "\n")
                    print(at, name, case["id"], got["seconds"], "s", file=sys.stderr, flush=True)
        except (BudgetExceeded, llm.ProviderUnavailable) as exc:
            note = f"stopped in captions {at + 1} to {at + len(block)}: {exc}"
            break
        for case, row in zip(block, rows[at:]):
            got = {n: saved[case["id"], n] for n in SYSTEMS}
            got[FIRST] = first_only(got["llm_multi"])
            row["pred"] |= {n: got[n]["pred"] for n in (*SYSTEMS, FIRST)}
            done.append(got)
    return done, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-llm", action="store_true")
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--budget-usd", type=float)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--reviewed", action="store_true", help="use reviewed_labels.json, and only those captions")
    args = ap.parse_args()
    settings = get_settings()
    if args.estimate:
        data = cases(labels=False)
        model = ("ollama/" if settings.llm_provider == "ollama" else "") + settings.llm_model
        print(json.dumps([estimate(data[: args.limit or 5], model), estimate(data, model)], indent=1))
        return
    if args.with_llm and args.budget_usd is None:
        sys.exit("--with-llm needs --budget-usd.")
    sample = json.loads((HERE / "sample.json").read_text("utf-8"))
    changed = [f for f, h in hashes().items() if sample["frozen_sha256"][f] != h]
    data, audited = cases(), "AI-drafted; not independently audited by a person"
    if args.reviewed:
        path = HERE / "reviewed_labels.json"
        if not path.exists():
            sys.exit("NOT RUN: reviewed_labels.json does not exist. Finish the review first (benchmark/real/review.py).")
        final = json.loads(path.read_text("utf-8"))
        data = [{**c, "labels": final["labels"][c["id"]]} for c in data if c["id"] in final["labels"]]
        audited = final["status"]
    data = data[: args.limit]
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(evaluate, data, chunksize=4))
    note, usage, model_rows = "not evaluated: no spending limit was given", None, []
    if args.with_llm:
        provider = llm.get_provider(replace(settings, llm_budget_usd=args.budget_usd, llm_ledger=settings.llm_ledger or str(LEDGER)), wait_seconds=90)
        model_rows, note = run_llm(data, rows, provider)
        usage = provider.ledger.summary()
        rows, data = rows[: len(model_rows)], data[: len(model_rows)]  # every system scored on the same captions
        if not rows:
            sys.exit(f"NOT EVALUATED: {note}")
    names = ["presence", "keywords", "strict", "single", "multi", "annotated"]
    llm_names = [*SYSTEMS, FIRST] if model_rows else []
    labels = [x for r in rows for x in r["labels"]]
    sentences = [s for r in rows for s in r["sentences"]]
    claims = [s for s in sentences if s["claims"]]
    read = [s for s in claims if s["read"]]
    witnesses = [w for r in rows for w in r["witnesses"]]
    fixes = [r["repair"] for r in rows if "repair" in r]
    conditional = [g for r in rows for g, c in zip(r["labels"], r["conditional"]) if c]
    solver_only = [(g, p) for r in rows if not r["has_x"] for g, p in zip(r["labels"], r["pred"]["annotated"])]
    summary = {
        "source": "VisText test split, crowd-written captions", "captions": len(rows), "tasks": len(labels),
        "frozen_files_changed_since_sampling": changed,
        "annotation_status": audited,
        "labels": {k: labels.count(k) for k in (*KINDS, "unclear")},
        "systems": {n: summarise(rows, n) for n in names + llm_names},
        "language_model": {"status": note or "evaluated", "usage": usage,
                           "reader_files_changed_since_pilot": reader_changes(), "model": settings.llm_model if usage else None,
                           "per_system": {n: tally(model_rows, n) for n in llm_names if n != FIRST}},
        "reading": {
            "sentences": len(sentences), "with_claims": len(claims),
            "expressible": sum(s["expressible"] for s in claims),
            "strict_read": sum(s["strict_read"] for s in claims), "strict_correct": sum(s["strict_ok"] for s in claims),
            "multi_read": len(read), "multi_first_reading_matches": sum(s["first"] for s in read),
            "multi_any_reading_matches": sum(s["any"] for s in read),
            "read_without_annotated_claim": sum(s["read"] and not s["claims"] for s in sentences)},
        "conditional_verdicts": {"count": len(conditional), "by_label": {k: conditional.count(k) for k in (*KINDS, "unclear")}},
        "interpretation_dependent": sum(sum(r["dependent"]) for r in rows),
        "solver_vs_oracle": {"tasks": len(solver_only), "agree": sum(g == p for g, p in solver_only)},
        "counterexamples": {"found": len(witnesses), "valid_by_oracle_check": sum(witnesses)},
        "counterexamples_from_readers": {
            n: {"found": len(ws), "consistent_with_annotated_claims": sum(ws)}
            for n in ("strict", "single", "multi") for ws in [[w for r in rows for w in r["system_witnesses"][n]]]},
        "repair": {s: fixes.count(s) for s in sorted(set(fixes))},
        "repair_check": {"complete_repairs_checked_by_oracle": len(checked := [
            r["repair_valid"] for r in rows if r.get("repair_valid") is not None]), "valid": sum(checked)},
        "latency_ms_per_caption": {
            n: {"median": round(statistics.median(v), 1), "max": round(max(v), 1)}
            for n in ("strict", "single", "multi", "annotated", "repair")
            if (v := [r["ms"][n] for r in rows if n in r["ms"]])}}
    if usage:  # a partial or paid run never replaces the offline results
        (HERE / "results_llm.json").write_text(json.dumps(summary, indent=1) + "\n", "utf-8")
    if args.limit or usage or args.reviewed:
        if args.reviewed and not args.limit and not usage:
            (HERE / "results_reviewed.json").write_text(json.dumps(summary, indent=1) + "\n", "utf-8")
        print(json.dumps(summary, indent=1))
        return
    # The frozen run is the held-out score. Anything later has seen these captions.
    # To reproduce it, put frozen/readings.py.txt in place of the current reader.
    tag = f"_{APP_VERSION}" if changed else ""  # results_after_fix.json is the 0.2.0 rerun and stays as it was
    (HERE / f"results{tag}.json").write_text(json.dumps(summary, indent=1) + "\n", "utf-8")
    with (HERE / f"predictions{tag}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        cols = names
        w.writerow(["caption_id", "task", "label", *cols])
        for r, c in zip(rows, data):
            for i, t in enumerate(c["tasks"]):
                w.writerow([r["id"], t["type"], r["labels"][i], *[r["pred"].get(n, [""] * 4)[i] for n in cols]])
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
