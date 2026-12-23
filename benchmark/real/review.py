"""Human review of the held-out labels by two people. Everything here stays on this computer.

  .venv/bin/python benchmark/real/review.py build --images PATH/images.zip
      writes review/index.html in the ignored VisText folder. Open it in a browser.
  .venv/bin/python benchmark/real/review.py merge A.json B.json
      reports agreement and writes review/resolve.html for the points that differ.
  .venv/bin/python benchmark/real/review.py merge A.json B.json --resolution R.json
      writes reviewed_labels.json (caption ids and labels only), used by: run.py --reviewed

Both people first label the same 30 captions, drawn at random, so agreement can be measured. The other
80 are split 40/40. Each person labels before seeing the draft, and the first answers are kept.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "backend")]
from benchmark.vistext_data import DIR, load  # noqa: E402

HERE, OUT = Path(__file__).parent, DIR / "review"
LABELS = ("determined", "ambiguous", "contradicted", "unclear")
SHARED, SEED = 30, 20261223
REVIEWERS = ("Lighittha", "Prithivraj")


def assign(ids: list[str], names=REVIEWERS) -> dict[str, list[str]]:
    """The same random 30 for both, then an even split of the rest."""
    order = random.Random(SEED).sample(sorted(ids), len(ids))
    shared, rest = order[:SHARED], order[SHARED:]
    return {n: shared + rest[k::len(names)] for k, n in enumerate(names)}


def words(c, names) -> str:
    def n(i): return names[i]
    t = c[0]
    if t in ("X", "XF"):
        return "A claim the tool cannot express, judged " + ("false for this chart" if t == "XF" else "compatible or unclear")
    if t == "b":
        return f"{n(c[1])} {c[2]} {c[3]}"
    if t == "ap":
        return f"{n(c[1])} is within 10% of {c[2]}"
    if t == "pr":
        return f"{n(c[1])} is {c[2]}, give or take less than {c[3]}"
    if t in ("top", "tie"):
        end = "highest" if c[1] == "max" else "lowest"
        who = " and ".join(n(i) for i in c[2:])
        if t == "tie":
            return f"{who} tie exactly for {end}"
        return f"{who} alone is {end}" if len(c) == 3 else f"{who} are the {len(c) - 2} {end}, in any order"
    if t == "rank":
        return f"{n(c[3])} is number {c[2]} counting from the {'highest' if c[1] == 'max' else 'lowest'}"
    if t == "all":
        return f"Every category {c[1]} {c[2]}"
    if t in ("cnt", "cge"):
        return f"{'Exactly' if t == 'cnt' else 'At least'} {c[1]} categories {c[2]} {c[3]}"
    if t == "seq":
        return f"Values go {'up' if c[1] == '<' else 'down'} at every step from {n(c[2])} to {n(c[-1])}"
    return f"{n(c[1])} {c[2]} {n(c[3])}"


def items(images: Path) -> list[dict]:
    """Everything the page shows, one entry per held-out caption."""
    from app.parsing.offline import OfflineParser
    from app.validation.evaluator import question
    from benchmark.real.annotations import CLAIMS
    from benchmark.real.cases import cases
    from app.schema.models import AuditRequest
    pictures = {r["id"]: r["img"] for r in load("test")}
    out = []
    for c in cases():
        ds, dom = c["dataset"], c["domain"]
        tasks = AuditRequest(dataset=ds, domain=dom, representation={"alt_text": "x"}, tasks=c["tasks"]).tasks
        out.append({
            "id": c["id"], "title": ds.title, "unit": ds.unit, "range": f"{dom.minimum} to {dom.maximum}, in steps of {dom.step}",
            "image": f"charts/{pictures[c['id']]}.png" if (images / f"{pictures[c['id']]}.png").exists() else "",
            "data": [[p.name, p.value] for p in ds.points], "questions": [question(t, ds) for t in tasks],
            "sentences": [{"text": s.text, "claims": [words(q, ds.names) for q in CLAIMS[c["id"]].get(k, [])]}
                          for k, s in enumerate(OfflineParser(ds).sentences(c["caption"]))],
            "draft": c["labels"]})
    return out


def page(mode: str, data) -> str:
    """The page with its data embedded. "<" is escaped so caption text cannot end the script."""
    blob = json.dumps({"mode": mode, "data": data}, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    return (HERE / "review_page.html").read_text("utf-8").replace("__DATA__", blob)


def build(archive: Path) -> Path:
    charts = OUT / "charts"
    charts.mkdir(parents=True, exist_ok=True)
    from benchmark.real.annotations import SAMPLE
    wanted = {r["img"] for r in load("test") if r["id"] in set(SAMPLE)}
    with zipfile.ZipFile(archive) as z:
        for img in wanted:
            if not (charts / f"{img}.png").exists():
                (charts / f"{img}.png").write_bytes(z.read(f"images/{img}.png"))
    data = items(charts)
    path = OUT / "index.html"
    path.write_text(page("label", {"items": data, "assigned": assign([d["id"] for d in data])}), "utf-8")
    (OUT / "items.json").write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    return path


# ------------------------------------------------------------------------------ merging


def kappa(pairs) -> float | None:
    """Cohen's kappa for two raters over the same questions."""
    if not pairs:
        return None
    n = len(pairs)
    seen = sum(a == b for a, b in pairs) / n
    chance = sum(sum(a == k for a, _ in pairs) * sum(b == k for _, b in pairs) for k in LABELS) / n**2
    return None if chance == 1 else (seen - chance) / (1 - chance)


def load_review(path: Path) -> dict:
    raw = json.loads(path.read_text("utf-8"))
    if raw.get("kind") != "parityproof-review" or not isinstance(raw.get("reviewer"), str):
        raise ValueError(f"{path.name} is not a review export")
    for cid, r in raw["captions"].items():
        if len(r["blind"]) != 4 or any(x not in LABELS for x in r["blind"]):
            raise ValueError(f"{path.name}: caption {cid} has missing or unknown labels")
    return raw


def merge(reviews: list[dict], draft: dict[str, list[str]], resolution: dict | None = None) -> dict:
    """Final labels where people agree; everything else must be resolved by a person.

    A question is open when the reviewers differ, or when any reviewer differs from the draft or
    rejects one of the caption's claims. Nothing is settled by the draft or by majority.
    """
    if len({r["reviewer"] for r in reviews}) != len(reviews):
        raise ValueError("The two files come from the same reviewer.")
    fixed = {(d["id"], d["question"]): d for d in (resolution or {}).get("decisions", [])}
    for d in fixed.values():
        if d["label"] not in LABELS or not str(d.get("reason", "")).strip():
            raise ValueError(f"The decision for {d['id']} needs a label and a reason.")
    final, waiting, both, with_draft, resolved, twice = {}, [], [], [], 0, 0
    for cid, drafted in draft.items():
        seen = [(r["reviewer"], r["captions"][cid]) for r in reviews if cid in r["captions"]]
        if not seen:
            continue
        twice += len(seen) == 2
        disputed = any(v == "no" for _, r in seen for v in r.get("claims", {}).values())
        labels = []
        for q in range(4):
            given = [r["blind"][q] for _, r in seen]
            if len(given) == 2:
                both.append(tuple(given))
            with_draft += [(g, drafted[q]) for g in given]
            if len({*given, drafted[q]}) == 1 and not disputed:
                labels.append(given[0])
            elif (cid, q) in fixed:
                labels.append(fixed[cid, q]["label"])
                resolved += 1
            else:
                labels.append(None)
                waiting.append({"id": cid, "question": q, "draft": drafted[q], "given": {n: r["blind"][q] for n, r in seen},
                                "claim_disputed": disputed,
                                "notes": {n: r["note"] for n, r in seen if r.get("note")}})
        if None not in labels:
            final[cid] = labels
    return {"captions_reviewed": len(final) + len({w["id"] for w in waiting}), "reviewed_by_two": twice,
            "between_reviewers": {"questions": len(both), "agree": sum(a == b for a, b in both), "kappa": kappa(both)},
            "reviewers_against_draft": {"questions": len(with_draft), "agree": sum(a == b for a, b in with_draft), "kappa": kappa(with_draft)},
            "resolved_by_discussion": resolved, "changed_from_draft": sum(a != b for c, ls in final.items() for a, b in zip(ls, draft[c])),
            "waiting": waiting, "final": final}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").add_argument("--images", type=Path, required=True, help="VisText images.zip")
    m = sub.add_parser("merge")
    m.add_argument("files", type=Path, nargs=2)
    m.add_argument("--resolution", type=Path)
    args = ap.parse_args()
    if args.cmd == "build":
        print(f"Open {build(args.images)}")
        return
    data = json.loads((OUT / "items.json").read_text("utf-8"))
    try:
        got = merge([load_review(f) for f in args.files], {d["id"]: d["draft"] for d in data},
                    json.loads(args.resolution.read_text("utf-8")) if args.resolution else None)
    except (ValueError, KeyError) as exc:
        sys.exit(f"Not merged: {exc}")
    print(json.dumps({k: v for k, v in got.items() if k not in ("waiting", "final")} | {"questions_waiting": len(got["waiting"])}, indent=1))
    if got["waiting"]:
        path = OUT / "resolve.html"
        path.write_text(page("resolve", {"items": data, "waiting": got["waiting"]}), "utf-8")
        print(f"{len(got['waiting'])} questions need a joint decision. Open {path}")
    status = (f"Labels checked by people: {len(got['final'])} captions, {got['reviewed_by_two']} of the reviewed captions seen by "
              f"both reviewers. {got['resolved_by_discussion']} questions settled by discussion.")
    if got["final"]:
        (HERE / "reviewed_labels.json").write_text(json.dumps(
            {"status": status, "labels": got["final"], **{k: got[k] for k in (
                "between_reviewers", "reviewers_against_draft", "changed_from_draft")}}, indent=1) + "\n", "utf-8")
        print(f"Wrote reviewed_labels.json for {len(got['final'])} finished captions.")


if __name__ == "__main__":
    main()
