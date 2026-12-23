"""Ten real development captions through every model system, under a small spending cap.

  .venv/bin/python benchmark/real/pilot.py                     offline check of the setup; no calls
  .venv/bin/python benchmark/real/pilot.py --budget-usd 2      live run with the configured provider
  .venv/bin/python benchmark/real/pilot.py --budget-usd 0      the same, for a free or local model only
  .venv/bin/python benchmark/real/pilot.py --budget-usd 2 --images FOLDER    also read three chart images

Claims were written by hand (AI-drafted) before any model saw these captions. They come from the
development split and are never part of the held-out score. The total spent is kept in a ledger file, so
running this twice cannot spend the cap twice, and finished answers are cached.

pilot_<model>.json is safe to publish. The version with caption text stays in the ignored data folder.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import replace
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
from app.config import get_settings  # noqa: E402
from app.parsing import llm  # noqa: E402
from app.parsing.llm_support import BudgetExceeded, Ledger  # noqa: E402
from app.parsing.offline import OfflineParser  # noqa: E402
from app.parsing.readings import read_offline  # noqa: E402
from app.schema.models import Representation, RobustRequest  # noqa: E402
from app.solvers.robust import robust_audit  # noqa: E402
from benchmark.external_vistext import rebuild  # noqa: E402
from benchmark.real.annotations import X, ap, b, bot, cnt, every, ex, mn, mx, rk, tie, up  # noqa: E402
from benchmark.real.cases import build  # noqa: E402
from benchmark.real.model_systems import (  # noqa: E402
    FIRST, SYSTEMS, as_claims, first_only, measure, robust_witnesses, run_case, run_system, tally, verdict,
)
from benchmark.real.oracle import expand  # noqa: E402
from benchmark.vistext_data import DIR, load  # noqa: E402

HERE, LOCAL = Path(__file__).parent, DIR / "pilot"
MAX_TOKENS = 8000  # at most; keeps the worst-case hold per call small enough for ten captions under $2
others = [b(i, "<", 200) for i in range(14) if i not in (6, 8)]
PILOT = {  # caption: (what it is here to test, {sentence: claims})
    "1532_01": ("approximate quantities", {0: [up(19, 10), b(19, "<", 40000), ap(19, 40000), b(10, "<", 50000), ap(10, 50000)], 1: [X]}),
    "3380_01": ("percentages; ties", {0: [every(">=", 80), every("<=", 100)], 1: [tie("max", 0, 1), ex(0, 100), ex(1, 100), mn(11)]}),
    "8780_01": ("implicit comparisons", {0: [mx(6)], 1: [rk("max", 2, 8)], 2: [b(6, ">", 200), b(8, ">", 200)], 3: others}),
    "4677_01": ("units; counts", {0: [cnt(2, ">", 600)], 1: [every(">=", 200)], 2: [X], 3: [X]}),
    "6963_01": ("ratios; ties", {0: [mx(0), mn(9), X, ("cmp", 2, "=", 3)]}),
    "7808_01": ("multi-series charts", {0: [X], 1: [X], 2: [X], 3: [X], 4: [X]}),
    "2592_02": ("numbers written in full", {0: [mx(0), ap(0, 7000)], 1: [bot(9, 8)]}),
    "1078_03": ("zero as an absence", {0: [ex(i, 0) for i in (7, 9, 10, 3, 8)]}),
    "2872_01": ("approximate ratios", {0: [mx(0)], 1: [rk("max", 2, 1), X]}),
    "3843_01": ("unsupported statements; a false count", {
        0: [cnt(1, "<", 500), b(0, "<", 500)], 1: [cnt(5, "<", 1000)], 2: [cnt(2, ">", 1500)], 3: [b(8, ">", 1500), b(7, ">", 1500)]}),
}
IMAGES = ("2872_01", "3380_01", "8780_01")


def pilot_cases() -> list[dict]:
    rows = {r["id"]: r for r in load("validation")}
    return [build(i, rows[i]["dataset"], rows[i]["caption"], claims) for i, (_, claims) in PILOT.items()]


def atoms(claims, n) -> set | None:
    """Claims reduced to elementary comparisons, so equivalent wordings compare equal."""
    if any(c is None or c[0] in ("X", "XF") for c in claims):
        return None
    out = set()
    for a in (a for c in claims for a in expand(c, n)):
        if a[0] == "cmp" and a[2] in (">", ">="):
            a = ("cmp", a[3], {">": "<", ">=": "<="}[a[2]], a[1])
        elif a[0] == "cmp" and a[2] == "=":
            a = ("cmp", min(a[1], a[3]), "=", max(a[1], a[3]))
        out.add(a)
    return out


def judge(case, sentences) -> list[dict]:
    """Compare what a system read with the annotation, sentence by sentence."""
    from pydantic import TypeAdapter

    from app.schema.models import Constraint
    adapter, names, out = TypeAdapter(Constraint), case["dataset"].names, []
    got = {s["start"]: s["readings"] for s in sentences}
    for n, s in enumerate(OfflineParser(case["dataset"]).sentences(case["caption"])):
        claims = PILOT[case["id"]][1].get(n, [])
        want, readings = atoms(claims, len(names)), []
        for r in got.get(s.start, []):
            span = {"source": "alt_text", "start": s.start, "end": s.end, "text": s.text}
            found = [as_claims(adapter.validate_python({**c, "span": span}), names) for c in r]
            readings.append(None if None in found else atoms([c for f in found for c in f], len(names)))
        if want is None:
            state = "read, but the annotation says it cannot be fully expressed" if readings else "correctly not read"
        elif not readings:
            state = "not read" if claims else "no claim, none read"
        else:
            state = "matches" if want in readings else "differs"
        out.append({"sentence": n, "outcome": state, "readings": len(readings)})
    return out


def offline(case) -> dict:
    began = time.perf_counter()
    rep = Representation(alt_text=case["caption"])
    rs = read_offline(case["dataset"], rep)
    res = robust_audit(RobustRequest(dataset=case["dataset"], domain=case["domain"], representation=rep, tasks=case["tasks"]))
    return {"pred": [verdict(r.finding) for r in res.results], "seconds": round(time.perf_counter() - began, 2),
            "counterexamples": robust_witnesses(case, res.results),
            "sentences": [{"start": s.span.start, "readings": [[c.model_dump(mode="json", exclude={"span"}) for c in r.constraints]
                                                                for r in s.readings]} for s in rs.sentences if s.readings]}


def compare_points(raw: dict, truth) -> dict:
    """Extracted chart against the data it was drawn from."""
    want = {p.name.casefold().strip(): float(p.value) for p in truth.points}
    try:
        got = {p["name"].casefold().strip(): float(p["value"].replace(",", "")) for p in raw["points"]}
    except ValueError:
        return {"readable": raw["readable"], "error": "a value was not a number"}
    both = want.keys() & got.keys()
    span = max(map(abs, want.values())) or 1.0
    gaps = sorted(abs(got[k] - want[k]) / span for k in both)
    return {"readable": raw["readable"], "chart_type": raw["chart_type"], "categories": len(want), "names_matched": len(both),
            "invented_names": len(got.keys() - want.keys()), "median_error_share_of_largest": round(gaps[len(gaps) // 2], 4) if gaps else None,
            "within_2_percent_of_largest": sum(g <= 0.02 for g in gaps)}


def read_images(provider, folder: Path) -> list[dict]:
    rows = {r["caption_id"]: r for r in json.loads((DIR / "data_validation.json").read_text("utf-8")) if r["caption_id"] in IMAGES}
    out = []
    for cid in IMAGES:
        before = len(provider.ledger.records)
        item: dict = {"id": cid}
        try:
            raw, item["model"] = llm.extract_chart((folder / f"{rows[cid]['img_id']}.png").read_bytes(), "image/png", provider)
            item |= compare_points(raw, rebuild(rows[cid]))
        except BudgetExceeded as exc:
            out.append({"id": cid, "error": str(exc)})
            break
        except llm.ProviderError as exc:
            item["error"] = str(exc)
        calls = [c for c in list(provider.ledger.records)[before:] if not c["cached"]]
        out.append(item | {"usd": round(sum(c["usd"] for c in calls), 6), "seconds": sum(c["seconds"] for c in calls)})
    return out


def report(data, results, images, provider, stopped) -> dict:
    rows = []
    for case, got in zip(data, results):
        names = {k: v for k, v in got.items()}
        rows.append({"id": case["id"], "tests": PILOT[case["id"]][0], "tasks": [t["type"] for t in case["tasks"]], "labels": case["labels"],
                     "systems": {n: {**{k: v for k, v in r.items() if k not in ("sentences", "unresolved")},
                                     **({"reading": judge(case, r["sentences"])} if "sentences" in r else {}),
                                     **({"unresolved_reasons": [u["reason"] for u in r["unresolved"]]} if "unresolved" in r else {})}
                                 for n, r in names.items()}})
    scores = {}
    for n in ("offline", *SYSTEMS, FIRST):
        pairs = [(g, p) for r in rows if n in r["systems"] for g, p in zip(r["labels"], r["systems"][n]["pred"]) if g != "unclear"]
        if pairs:
            read = [s["outcome"] for r in rows for s in r["systems"][n].get("reading", [])]
            scores[n] = {**{k: None if v is None else round(v, 4) for k, v in measure(pairs).items()}, "scored": len(pairs), "answered": sum(p != "abstain" for _, p in pairs), "correct": sum(g == p for g, p in pairs),
                         "wrong": sum(p not in ("abstain", g) for g, p in pairs),
                         "false_assurance_count": sum(p == "determined" != g for g, p in pairs),
                         "sentence_outcomes": {k: read.count(k) for k in sorted(set(read))}}
    out = {"split": "VisText validation (development). Not a benchmark score: ten hand-picked captions.",
           "annotation_status": "AI-drafted before any model call; not independently audited by a person",
           "run": datetime.now(UTC).isoformat(timespec="seconds"), "captions_finished": len(rows), "scores": scores}
    if provider is None:
        return out | {"language_model": "not evaluated: no spending limit was given", "captions": rows}
    return out | {"language_model": stopped or "evaluated", "requested_model": provider.model, "max_output_tokens": provider.max_tokens,
                  "effort": provider.effort, "usage_this_run": provider.ledger.summary(),
                  "spent_total_usd": round(provider.ledger.spent, 6), "cap_usd": provider.ledger.cap,
                  "per_system": {n: tally(results, n) for n in SYSTEMS} if results else {},
                  "images": images, "captions": rows}


def run(data, provider, images: Path | None = None) -> tuple[dict, list]:
    results, stopped, pictures, local = [], "", [], {}
    if provider and provider.model.startswith("ollama/"):  # free, so run system by system: the prompt stays loaded
        for name in SYSTEMS:
            for case in data:
                local.setdefault(case["id"], {})[name] = run_system(case, provider, name)
                print(name, case["id"], local[case["id"]][name]["seconds"], "s", file=sys.stderr, flush=True)
    for got in local.values():
        got[FIRST] = first_only(got["llm_multi"])
    for case in data:
        try:
            got = local.get(case["id"]) or (run_case(case, provider) if provider else {})
        except (BudgetExceeded, llm.ProviderUnavailable) as exc:
            stopped = f"stopped before finishing {case['id']}: {exc}"
            break
        results.append({"offline": offline(case), **got})
    if provider and images and not stopped:
        pictures = read_images(provider, images)
    return report(data, results, pictures, provider, stopped), results


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--budget-usd", type=float)
    args.add_argument("--images", type=Path)
    args.add_argument("--limit", type=int)
    args.add_argument("--tag", default="", help="added to the output file name")
    args = args.parse_args()
    data, provider = pilot_cases()[: args.limit], None
    LOCAL.mkdir(parents=True, exist_ok=True)
    if args.budget_usd is not None:
        settings = replace(get_settings(), llm_budget_usd=args.budget_usd, llm_cache_dir=str(LOCAL / "cache"),
                           llm_ledger=os.environ.get("PARITYPROOF_LLM_LEDGER") or str(LOCAL / "spending.json"))
        try:
            provider = llm.get_provider(settings, wait_seconds=90)
        except llm.ProviderUnavailable as exc:
            sys.exit(f"NOT RUN: {exc}")
        provider.max_tokens = min(provider.max_tokens, MAX_TOKENS)
        print(f"Already spent: ${provider.ledger.spent:.4f} of ${args.budget_usd:.2f}", file=sys.stderr)
    out, results = run(data, provider, args.images)
    if provider:
        name = re.sub(r"[^a-z0-9.]+", "-", provider.model.lower()) + args.tag
        (HERE / f"pilot_{name}.json").write_text(json.dumps(out, indent=1) + "\n", "utf-8")
        full = [{"id": c["id"], "caption": c["caption"], "data": {p.name: p.value for p in c["dataset"].points}, "labels": c["labels"], **r}
                for c, r in zip(data, results)]
        (LOCAL / f"with_text_{name}.json").write_text(json.dumps(full, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(json.dumps(out if provider else {k: v for k, v in out.items() if k != "captions"}, indent=1))
    if not provider:
        size = sum(Ledger.ceiling("claude-opus-5-6", "x" * 5000, [{"type": "text", "text": c["caption"]}], {}, MAX_TOKENS) for c in data)
        print(f"Labels: {[(c['id'], c['labels']) for c in data]}\nLargest hold per call is about ${size / len(data):.2f}.", file=sys.stderr)


if __name__ == "__main__":
    main()
