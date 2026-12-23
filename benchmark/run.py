"""Evaluate ParityProof and baselines on ParityBench and save machine-generated results.

    python benchmark/run.py [--split dev|eval] [--with-llm]

Only the evaluation split is written to results/summary.json.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]

import z3  # noqa: E402
from pydantic import TypeAdapter  # noqa: E402

from app.config import APP_VERSION, get_settings  # noqa: E402
from app.parsing.llm import ProviderUnavailable, get_provider, llm_available  # noqa: E402
from app.parsing.offline import OfflineParser  # noqa: E402
from app.repair.engine import repair  # noqa: E402
from app.schema.models import AuditRequest, Constraint, ParseResult, Span  # noqa: E402
from app.solvers.audit import audit, solve_task, with_ids  # noqa: E402
from app.validation.evaluator import holds, question  # noqa: E402
from benchmark.baselines import llm, simple  # noqa: E402
from benchmark.ground_truth.enumerator import solve, valid_witness  # noqa: E402

DATA = ROOT / "benchmark" / "datasets" / "paritybench.jsonl"
RESULTS = ROOT / "benchmark" / "results"
LABELS = ("answerable", "ambiguous", "contradictory")
STATUS = {"DETERMINED": "answerable", "AMBIGUOUS": "ambiguous", "CONTRADICTED": "contradictory", "UNVERIFIED": "abstain"}
ADAPTER = TypeAdapter(Constraint)


def request(case) -> AuditRequest:
    return AuditRequest(dataset=case["dataset"], domain=case["domain"], representation=case["representation"], tasks=[case["task"]])


def plain(c) -> dict:
    return c.model_dump(exclude={"id", "span", "origin"})


def truth_args(case, constraints=None):
    pts = case["dataset"]["points"]
    return ([p["name"] for p in pts], [p["value"] for p in pts], case["domain"],
            case["gold_constraints"] if constraints is None else constraints, case["task"])


def evaluate(case) -> dict:
    """Timed serially: one process, no contention."""
    req = request(case)
    t = time.perf_counter()
    r = audit(req)
    ms = (time.perf_counter() - t) * 1000
    res = r.results[0]
    span = Span(source="alt_text", start=0, end=1, text="x")
    typed = [ADAPTER.validate_python({**c, "span": span, "origin": "user"}) for c in case["gold_constraints"]]
    oracle = solve_task(req.dataset, req.domain, ParseResult(method="gold", constraints=typed), with_ids(req.tasks)[0], req.options)
    out = {
        "id": case["id"], "gold": case["label"], "tags": case["tags"], "latency_ms": round(ms, 3),
        "full": STATUS[res.status], "gold_constraints": STATUS[oracle.status],
        "presence": simple.presence(case), "keywords": simple.keywords(case),
        "parser_only": simple.direct(case, r.parse, holds, req.dataset.values()),
        "unresolved": [u.span.text for u in r.parse.unresolved],
    }
    want, got = Counter(c.key() for c in typed), Counter(c.key() for c in r.parse.constraints)
    out["parser"] = {"gold": want.total(), "predicted": got.total(), "matched": (want & got).total()}
    for name, x in (("witness", res.witness), ("oracle_witness", oracle.witness)):
        if x:
            out[name] = {
                "values": [p.value for p in x.values], "l1": x.l1_distance, "minimality": x.minimality,
                "valid": valid_witness(*truth_args(case), [p.value for p in x.values]),
                "l1_matches_exhaustive": case["min_l1"] is not None and F(x.l1_distance) == F(case["min_l1"])}
    return out


def evaluate_repair(case) -> dict:
    """Repairs are judged by re-parsing the proposed text and enumerating, not by the solver."""
    r = repair(request(case))
    out = {"id": case["id"], "status": r.status, "statements": len(r.additions), "words": r.added_words,
           "corrections": len(r.corrections)}
    if r.status in ("repaired", "partial"):
        parsed = OfflineParser(request(case).dataset).parse(r.proposed)
        label = solve(*truth_args(case, [plain(c) for c in parsed.constraints]))["label"]
        out["success"] = not parsed.unresolved and label == "answerable"
    return out


def wilson(k, n):
    if not n:
        return None
    z, p = 1.96, k / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((mid - half) / (1 + z * z / n), 4), round((mid + half) / (1 + z * z / n), 4)]


def ratio(a, b):
    return round(a / b, 4) if b else None


def metrics(pairs) -> dict:
    """Abstentions stay in the denominator: they cost recall for the gold class."""
    per, conf = {}, {g: dict.fromkeys((*LABELS, "abstain"), 0) for g in LABELS}
    for g, p in pairs:
        conf[g][p] += 1
    for c in LABELS:
        tp, pred, gold = conf[c][c], sum(conf[g][c] for g in LABELS), sum(conf[c].values())
        pr, rc = tp / pred if pred else 0.0, tp / gold if gold else 0.0
        per[c] = {"precision": ratio(tp, pred), "recall": ratio(tp, gold), "support": gold,
                  "f1": round(2 * pr * rc / (pr + rc), 4) if pr + rc else 0.0}
    bad = [p for g, p in pairs if g != "answerable"]
    fa, ab = bad.count("answerable"), sum(p == "abstain" for _, p in pairs)
    decided = [(g, p) for g, p in pairs if p != "abstain"]
    return {"macro_f1": round(sum(per[c]["f1"] for c in LABELS) / 3, 4), "per_class": per, "confusion": conf,
            "false_assurance_rate": ratio(fa, len(bad)), "false_assurance_count": fa, "false_assurance_ci95": wilson(fa, len(bad)),
            "not_answerable_count": len(bad), "abstention_rate": ratio(ab, len(pairs)),
            "accuracy_when_decided": ratio(sum(g == p for g, p in decided), len(decided))}


SYSTEMS = [
    ("presence", "Alt-text presence check", "Any accessible text counts as answerable."),
    ("keywords", "Keyword coverage", "Looks for words related to the question."),
    ("llm_review", "LLM-only accessibility review", "Sees source data and text; no solver."),
    ("llm_qa", "LLM-only question answering", "Sees text only; may abstain."),
    ("parser_only", "Parser-only ablation", "Same parser and truth check; no solver."),
    ("full", "Full ParityProof (offline parser)", "Parser, solver and independent verifier."),
    ("gold_constraints", "Solver with gold constraints", "Upper bound: perfect parsing assumed."),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "eval"], default="eval")
    ap.add_argument("--with-llm", action="store_true")
    args = ap.parse_args()
    if args.with_llm and get_settings().llm_budget_usd is None:
        sys.exit("--with-llm makes 800 paid calls. Set PARITYPROOF_LLM_BUDGET_USD first.")
    raw = DATA.read_bytes()
    everything = [json.loads(x) for x in raw.decode().splitlines()]
    cases = [c for c in everything if c["split"] == args.split]
    evaluate(cases[0])  # warm-up, not timed
    rows = [evaluate(c) for c in cases]
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        fixes = list(pool.map(evaluate_repair, [c for c in cases if c["label"] != "answerable"], chunksize=8))

    why = ("Not requested for this run (use --with-llm)." if llm_available(get_settings())
           else "No language-model credentials were configured for this run.")
    skipped = dict.fromkeys(("llm_review", "llm_qa"), why)
    model = None
    if args.with_llm:
        try:
            provider = get_provider(get_settings())
            for row, c in zip(rows, cases):
                req = request(c)
                q = question(req.tasks[0], req.dataset)
                row["llm_review"], row["llm_qa"] = llm.review(c, q, provider), llm.answer(c, q, provider)
            skipped, model = {}, provider.model
        except ProviderUnavailable as exc:
            skipped = dict.fromkeys(skipped, str(exc))

    systems = []
    for key, name, note in SYSTEMS:
        s = {"key": key, "name": name, "note": note, "evaluated": key not in skipped}
        if key in skipped:
            s["reason"] = skipped[key]
        else:
            s["metrics"] = metrics([(r["gold"], r[key]) for r in rows])
            s["by_tag"] = {
                t: {"n": len(sub), "accuracy": ratio(sum(r["gold"] == r[key] for r in sub), len(sub)),
                    "abstained": sum(r[key] == "abstain" for r in sub)}
                for t in sorted({t for r in rows for t in r["tags"]})
                if (sub := [r for r in rows if t in r["tags"]])}
        systems.append(s)

    def witness_stats(key):
        w = [r[key] for r in rows if key in r]
        return {"reported": len(w), "valid": sum(x["valid"] for x in w), "validity": ratio(sum(x["valid"] for x in w), len(w)),
                "minimality_proven": sum(x["minimality"] == "proven" for x in w),
                "l1_equals_exhaustive_minimum": sum(x["l1_matches_exhaustive"] for x in w)}

    def repair_stats(label):
        gold = {c["id"] for c in cases if c["label"] == label}
        f = [x for x in fixes if x["id"] in gold]
        tried = [x for x in f if "success" in x]
        added = [x["words"] for x in tried if x["statements"]]
        return {"cases": len(f), "attempted": len(tried), "blocked": sum(x["status"] == "blocked" for x in f),
                "not_needed": sum(x["status"] == "not_needed" for x in f),
                "successful": sum(x["success"] for x in tried), "success_rate_of_attempted": ratio(sum(x["success"] for x in tried), len(tried)),
                "success_rate_of_all": ratio(sum(x["success"] for x in tried), len(f)),
                "median_added_words": statistics.median(added) if added else None, "max_added_words": max(added, default=None)}

    lat = sorted(r["latency_ms"] for r in rows)
    solved = sorted(r["latency_ms"] for r in rows if r["full"] in ("answerable", "ambiguous"))
    ps = {k: sum(r["parser"][k] for r in rows) for k in ("gold", "predicted", "matched")}
    summary = {
        "benchmark": "ParityBench", "split": args.split, "evaluated_cases": len(rows), "total_cases": len(everything),
        "labels": Counter(r["gold"] for r in rows), "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": {"parityproof": APP_VERSION, "z3": z3.get_version_string(), "python": platform.python_version(), "platform": platform.system()},
        "language_model": model, "systems": systems,
        "parser": {**ps, "precision": ratio(ps["matched"], ps["predicted"]), "recall": ratio(ps["matched"], ps["gold"]),
                   "exact_case_match": ratio(sum(r["parser"]["matched"] == r["parser"]["gold"] == r["parser"]["predicted"] for r in rows), len(rows))},
        "witnesses": {"full": witness_stats("witness"), "gold_constraints": witness_stats("oracle_witness")},
        "repair": {k: repair_stats(k) for k in ("ambiguous", "contradictory")},
        "latency_ms": {"median": round(statistics.median(lat), 2), "p95": round(lat[math.ceil(.95 * len(lat)) - 1], 2),
                       "median_when_solver_ran": round(statistics.median(solved), 2),
                       "p95_when_solver_ran": round(solved[math.ceil(.95 * len(solved)) - 1], 2),
                       "scope": "full audit of one task, single process, excludes HTTP"},
        "notes": [
            "Synthetic data written by the same author as the parser, so scores do not estimate performance on real descriptions.",
            "25% of evaluation sentences use paraphrases absent from the development split.",
            "Ground truth comes from exhaustive enumeration that shares no code with the production solver.",
            "Abstentions count against recall and macro-F1.",
        ]}
    prefix = "" if args.split == "eval" else "dev_"
    (RESULTS / f"{prefix}summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    with open(RESULTS / f"{prefix}predictions.csv", "w", newline="") as fh:
        cols = ["id", "gold", *[k for k, *_ in SYSTEMS if k not in skipped], "latency_ms"]
        w = csv.DictWriter(fh, cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (RESULTS / f"{prefix}repairs.json").write_text(json.dumps(fixes, indent=1) + "\n")
    for s in systems:
        m = s.get("metrics")
        print(f"{s['name']:36}", f"F1 {m['macro_f1']:.3f}  false-assurance {m['false_assurance_rate']:.3f}  abstain {m['abstention_rate']:.3f}" if m else "not evaluated")
    print(json.dumps({k: summary[k] for k in ("parser", "witnesses", "repair", "latency_ms")}, indent=1))
    return rows


if __name__ == "__main__":
    main()
