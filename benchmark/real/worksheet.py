"""Write a review form so a person can audit the annotations. Contains caption text: keep it local."""
import csv
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / "backend")]
from app.parsing.offline import OfflineParser  # noqa: E402
from benchmark.real.annotations import CLAIMS  # noqa: E402
from benchmark.real.cases import cases  # noqa: E402
from benchmark.vistext_data import DIR  # noqa: E402

ops = {"b": 1, "ap": 1, "pr": 1}


def words(c, names) -> str:
    def n(i): return names[i]
    t = c[0]
    if t in ("X", "XF"):
        return "claim outside the language, judged " + ("false" if t == "XF" else "compatible or unclear")
    if t in ops:
        rest = {"b": lambda: f"{c[2]} {c[3]}", "ap": lambda: f"within 10% of {c[2]}",
                "pr": lambda: f"{c[2]} give or take less than {c[3]}"}[t]()
        return f"{n(c[1])} {rest}"
    if t in ("top", "tie"):
        end = "highest" if c[1] == "max" else "lowest"
        return f"{end} ({'tied' if t == 'tie' else 'alone or as a group'}): " + ", ".join(n(i) for i in c[2:])
    if t == "rank":
        return f"number {c[2]} from the {'top' if c[1] == 'max' else 'bottom'}: {n(c[3])}"
    if t == "all":
        return f"every category {c[1]} {c[2]}"
    if t in ("cnt", "cge"):
        return f"{'exactly' if t == 'cnt' else 'at least'} {c[1]} categories {c[2]} {c[3]}"
    if t == "seq":
        return f"values go {'up' if c[1] == '<' else 'down'} at every step: " + ", ".join(n(i) for i in c[2:])
    return f"{n(c[1])} {c[2]} {n(c[3])}"


out = DIR / "annotation_worksheet.csv"
with out.open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["caption_id", "sentence", "text", "drafted claims", "data", "reviewer: correct? (y/n)", "reviewer: correction"])
    for c in cases(labels=False):
        data = "; ".join(f"{p.name}={p.value}" for p in c["dataset"].points)
        for k, s in enumerate(OfflineParser(c["dataset"]).sentences(c["caption"])):
            got = CLAIMS[c["id"]].get(k, [])
            text = " | ".join(words(q, c["dataset"].names) for q in got) or "no checkable claim"
            w.writerow([c["id"], k, "'" + s.text if s.text[:1] in "=+-@" else s.text, text, data, "", ""])
print(out)
