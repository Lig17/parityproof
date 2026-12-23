"""Deterministic ParityBench generator. Standard library plus the independent enumerator only."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from fractions import Fraction as F
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from benchmark.ground_truth.enumerator import solve  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "datasets" / "paritybench.jsonl"
SEED = 20261223
# "inference" = answerable only by combining statements; reserved because random drafts rarely hit it.
QUOTA = {"dev": {"answerable": 22, "inference": 12, "ambiguous": 33, "contradictory": 33},
         "eval": {"answerable": 86, "inference": 48, "ambiguous": 133, "contradictory": 133}}
TOPICS = [
    ("Center", "bar", "kits", "received", "centers", ["Center A", "Center B", "Center C", "Center D", "Center E", "Center F"]),
    ("Region", "bar", "units", "sold", "regions", ["North", "South", "East", "West", "Central", "Coastal"]),
    ("School", "bar", "students", "had", "schools", ["Oak High", "Elm High", "Pine High", "Birch High", "Cedar High", "Maple High"]),
    ("City", "bar", "\u00b0C", "recorded", "cities", ["Oslo", "Quito", "Cairo", "Lima", "Perth", "Delhi"]),
    ("Month", "line", "visits", "recorded", "months", ["January", "February", "March", "April", "May", "June"]),
    ("Quarter", "line", "%", "recorded", "quarters", ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"]),
]
# (minimum, step); the number of levels depends on chart size so that enumeration stays exhaustive
RANGES = [("0", "1"), ("0", "5"), ("100", "10"), ("-6", "1"), ("-6", "1"), ("0", "0.1"), ("0", "0.5"), ("1000", "250")]
LEVELS = {3: 21, 4: 13, 5: 9, 6: 7}
OPS = {">": ("more than", "over"), ">=": ("at least", "no fewer than"),
       "<": ("less than", "under"), "<=": ("at most", "no more than")}
NUMBER = {3: "three", 4: "four", 5: "five", 6: "six"}
INVERSE = {">": "<=", ">=": "<", "<": ">=", "<=": ">"}


def show(v: F) -> str:
    s = f"{float(v):.4f}".rstrip("0").rstrip(".")
    assert F(s) == v
    return s


def templates(c, T, n, held_out):
    """English for one fact. Held-out phrasings appear only in the evaluation split."""
    _, _, unit, verb, plural, _ = T
    q = lambda v: f"{v}%" if unit == "%" else f"{v} {unit}"  # noqa: E731
    t = c["type"]
    if t == "exact":
        e, v = c["entity"], q(c["value"])
        return ([f"{e} is where {v} were logged.", f"For {e}, the figure stood at {v}.", f"We see {v} at {e}."]
                if held_out else [f"{e} {verb} {v}.", f"The value for {e} is {v}.", f"{e}: {v}."])
    if t == "rounded":
        e, v, i = c["entity"], q(c["value"]), c["increment"]
        return ([f"To the nearest {i}, {e} came to {v}."] if held_out
                else [f"{e} {verb} {v}, rounded to the nearest {i}."])
    if t == "bound":
        e, v = c["entity"], q(c["value"])
        a, b = OPS[c["op"]]
        return ([f"The figure for {e} came in at {a} {v}."] if held_out else [f"{e} {verb} {a} {v}.", f"{e} {verb} {b} {v}."]
                if c["op"] != ">=" else [f"{e} {verb} {a} {v}."])
    if t == "all_bound":
        a, _ = OPS[c["op"]]
        return ([f"Every single one of the {plural} came in at {a} {q(c['value'])}."] if held_out
                else [f"All {NUMBER[n]} {plural} {verb} {a} {q(c['value'])}."])
    if t == "count_threshold":
        a, _ = OPS[c["op"]]
        k = ["zero", "one", "two", "three", "four", "five", "six"][c["count"]]
        return ([f"Precisely {k} of the {plural} came in at {a} {q(c['value'])}."] if held_out
                else [f"Exactly {k} {plural} {verb} {a} {q(c['value'])}."])
    if t == "total":
        v = q(c["value"])
        return ([f"Summed over every {T[0].lower()}, the values come to {v}.", f"Together the {NUMBER[n]} {plural} add up to {v}."]
                if held_out else [f"The {NUMBER[n]} {plural} {verb} a total of {v}.", f"The total is {v}."])
    if t == "compare":
        a, b = c["left"], c["right"]
        hi = c["op"] == ">"
        return ([f"{a} came in {'ahead of' if hi else 'behind'} {b}.", f"{b} {'trails' if hi else 'outperforms'} {a}."] if held_out
                else [f"{a} {verb} {'more' if hi else 'less'} than {b}.", f"{a} is {'higher' if hi else 'lower'} than {b}."])
    if t == "equal":
        a, b = c["left"], c["right"]
        return ([f"There was nothing between {a} and {b}."] if held_out
                else [f"{a} and {b} {verb} the same amount.", f"{a} equals {b}."])
    if t == "difference":
        a, b, v = c["left"], c["right"], q(c["value"])
        if c["absolute"]:
            return [f"{a} and {b} are {v} apart."] if held_out else [f"The difference between {a} and {b} is {v}."]
        return ([f"{a} leads {b} by {v}.", f"{b} trails {a} by {v}."] if held_out
                else [f"{a} exceeds {b} by {v}.", f"{a} {verb} {v} more than {b}."])
    if t == "unique_extreme":
        e, hi = c["entity"], c["kind"] == "max"
        return ([f"{e} tops the chart." if hi else f"{e} sits at the bottom of the chart.",
                 f"No other {T[0].lower()} matched {e}, which {'led' if hi else 'came last'}."] if held_out
                else [f"{e} {verb} the {'most' if hi else 'least'}.", f"The {'highest' if hi else 'lowest'} value is for {e}.",
                      f"{e} has the {'highest' if hi else 'lowest'} value."])
    if t == "tied_extreme":
        names = ", ".join(c["entities"][:-1]) + " and " + c["entities"][-1]
        w = "highest" if c["kind"] == "max" else "lowest"
        return ([f"{names} share the {w} value."] if held_out else [f"{names} tied for the {w} value."])
    if t == "extreme_value":
        hi, v = c["kind"] == "max", q(c["value"])
        return ([f"Values {'peak' if hi else 'bottom out'} at {v}."] if held_out
                else [f"The {'highest' if hi else 'lowest'} value is {v}."])
    d = c["direction"]
    return ({"increasing": [f"Each {T[0].lower()} beat the one before it."],
             "decreasing": [f"Each {T[0].lower()} was below the one before it."]}.get(d) if held_out else None) or {
        "increasing": [f"Values increase across all {NUMBER[n]} {plural}."],
        "decreasing": [f"Values decrease across all {NUMBER[n]} {plural}."],
        "constant": [f"Values remain constant across all {NUMBER[n]} {plural}."],
        "nondecreasing": ["Values never decrease."], "nonincreasing": ["Values never increase."]}[d]


def random_fact(rng, names, vals, step, ordered, truthful=True):
    """A random fact; its constants come from the data, or are perturbed to make it false."""
    V = dict(zip(names, vals))
    a, b = rng.sample(names, 2)
    bump = F(0) if truthful else step * rng.choice([-2, -1, 1, 2])
    kind = rng.choice(["exact", "exact", "rounded", "bound", "all_bound", "count_threshold", "total", "compare",
                       "compare", "difference", "difference", "extreme", "extreme", "extreme", "extreme_value"]
                      + (["trend"] * 3 if ordered else []))
    if kind == "exact":
        return {"type": "exact", "entity": a, "value": show(V[a] + bump)}
    if kind == "rounded":
        inc = step * 5
        return {"type": "rounded", "entity": a, "value": show(round(V[a] / inc) * inc + bump * 5), "increment": show(inc)}
    if kind in ("bound", "all_bound", "count_threshold"):
        op, v = rng.choice(list(OPS)), rng.choice(vals) + step * rng.choice([-1, 0, 1])
        test = {">": lambda x: x > v, ">=": lambda x: x >= v, "<": lambda x: x < v, "<=": lambda x: x <= v}
        if kind == "count_threshold":
            k = sum(map(test[op], vals)) + (0 if truthful else rng.choice([-1, 1]))
            return None if not 1 < k < len(vals) else {"type": kind, "count": k, "op": op, "value": show(v)}
        if kind == "all_bound":
            return None if all(map(test[op], vals)) != truthful else {"type": kind, "op": op, "value": show(v)}
        if test[op](V[a]) != truthful:
            op = INVERSE[op]
        return {"type": "bound", "entity": a, "op": op, "value": show(v)}
    if kind == "total":
        return {"type": "total", "value": show(sum(vals) + bump)}
    if kind == "compare":
        if V[a] == V[b]:
            return {"type": "equal", "left": a, "right": b} if truthful else {"type": "compare", "left": a, "op": ">", "right": b}
        return {"type": "compare", "left": a, "op": ">" if (V[a] > V[b]) == truthful else "<", "right": b}
    if kind == "difference":
        if V[a] < V[b]:
            a, b = b, a
        d = V[a] - V[b] + bump
        return None if d <= 0 else {"type": "difference", "left": a, "right": b, "value": show(d), "absolute": rng.random() < .3}
    if kind == "extreme_value":
        k = rng.choice(["max", "min"])
        return {"type": kind, "kind": k, "value": show((max if k == "max" else min)(vals) + bump)}
    if kind == "extreme":
        k = rng.choice(["max", "min"])
        best = (max if k == "max" else min)(vals)
        at = [n for n in names if V[n] == best]
        if not truthful:
            others = [n for n in names if n not in at]
            return {"type": "unique_extreme", "kind": k, "entity": rng.choice(others)} if others else None
        return ({"type": "unique_extreme", "kind": k, "entity": at[0]} if len(at) == 1
                else {"type": "tied_extreme", "kind": k, "entities": at})
    d = [y - x for x, y in zip(vals, vals[1:])]
    true = [k for k, ok in {"increasing": all(x > 0 for x in d), "decreasing": all(x < 0 for x in d),
                            "constant": not any(d), "nondecreasing": all(x >= 0 for x in d),
                            "nonincreasing": all(x <= 0 for x in d)}.items() if ok]
    pool = true if truthful else [k for k in ("increasing", "decreasing", "nondecreasing", "nonincreasing") if k not in true]
    return {"type": "trend", "direction": rng.choice(pool)} if pool else None


def draft(rng, split):
    T = rng.choice(TOPICS)
    n = rng.choice([3, 3, 4, 4, 5, 6])
    names = T[5][:n]
    lo, step = map(F, rng.choice([r for r in RANGES if T[2] in ("%", "\u00b0C") or "." not in r[1]
                              if not r[0].startswith("-") or T[2] == "\u00b0C"]))
    levels = LEVELS[n]
    hi = lo + step * (levels - 1)
    vals = [lo + step * rng.randrange(levels) for _ in range(n)]
    if rng.random() < .25:
        i, j = rng.sample(range(n), 2)
        vals[i] = vals[j]
    ordered = T[1] == "line"
    if ordered and rng.random() < .5:
        vals.sort(reverse=rng.random() < .5)
    a, b = rng.sample(names, 2)
    kind = rng.choice(["lookup", "maximum", "minimum", "ordering", "difference", "threshold"] + (["trend"] * 2 if ordered else []))
    task = {"type": kind}
    if kind in ("lookup", "threshold"):
        task["entity"] = a
    if kind in ("ordering", "difference"):
        task.update(left=a, right=b)
    if kind == "threshold":
        task.update(op=rng.choice(list(OPS)), value=show(rng.choice(vals) + step * rng.choice([-1, 0, 1])))
    want_false = rng.random() < .4
    facts, tags = [], set()
    total_facts = rng.randrange(1, 5)
    for i in range(total_facts):
        f = random_fact(rng, names, vals, step, ordered, truthful=not (want_false and i == 0))
        if f and f not in facts:
            facts.append(f)
    if not facts:
        return None
    rng.shuffle(facts)
    held = [split == "eval" and rng.random() < .25 for _ in facts]
    sentences = [rng.choice(templates(f, T, n, h)) for f, h in zip(facts, held)]
    if any(held):
        tags.add("held_out_paraphrase")
    table, table_facts = "", []
    if rng.random() < .22:
        rows = list(zip(names, vals))
        if rng.random() < .3:
            rows = sorted(rng.sample(rows, n - 1), key=lambda r: names.index(r[0]))
            tags.add("partial_table")
        else:
            tags.add("full_table")
        table_facts = [{"type": "exact", "entity": e, "value": show(v)} for e, v in rows]
        table = "\n".join([f"{T[0]},Value ({T[2]})", *[f"{f['entity']},{f['value']}" for f in table_facts]])
    gold = facts + table_facts
    domain = {"minimum": show(lo), "maximum": show(hi), "step": show(step), "unit": T[2]}
    shown = [show(v) for v in vals]
    truth = solve(names, shown, domain, gold, task)
    single = [solve(names, shown, domain, [c], task)["label"] for c in gold]
    if truth["label"] == "answerable":
        text_only = solve(names, shown, domain, facts, task)["label"]
        if table and text_only != "answerable":
            tags.add("table_resolves_text")
        if not table and "answerable" not in single:
            tags.add("multi_fact_inference")
    if truth["label"] == "contradictory" and len(truth["false"]) < len(gold):
        tags.add("mixed_true_and_false")
    if len(set(vals)) < n:
        tags.add("equal_values")
    if any(f["type"] == "tied_extreme" for f in facts):
        tags.add("stated_tie")
    if any(f["type"] == "rounded" for f in facts):
        tags.add("rounded_statement")
    if min(vals) < 0:
        tags.add("negative_values")
    if step.denominator != 1:
        tags.add("decimal_values")
    cut = rng.randrange(len(sentences) + 1) if len(sentences) > 2 else len(sentences)
    return {
        "split": split, "label": truth["label"], "min_l1": truth["min_l1"], "tags": sorted(tags),
        "dataset": {"title": f"Values by {T[0].lower()}", "chart_type": T[1], "unit": T[2], "category_label": T[0],
                    "points": [{"name": x, "value": v} for x, v in zip(names, shown)]},
        "domain": domain, "task": task,
        "representation": {"alt_text": " ".join(sentences[:cut]), "long_description": " ".join(sentences[cut:]), "table": table},
        "gold_constraints": gold,
    }


def generate(seed: int = SEED) -> list[dict]:
    cases, seen = [], set()
    for split, quota in QUOTA.items():
        rng, left = random.Random(f"{seed}:{split}"), dict(quota)
        while any(left.values()):
            c = draft(rng, split)
            if c is None:
                continue
            slot = "inference" if "multi_fact_inference" in c["tags"] else c["label"]
            if not left[slot]:
                continue
            key = json.dumps([c["dataset"], c["task"], c["representation"]], sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            left[slot] -= 1
            cases.append({"id": f"{split}-{len(cases):03d}", **c})
    return cases


def serialise(cases) -> str:
    return "".join(json.dumps(c, ensure_ascii=False, sort_keys=True) + "\n" for c in cases)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if the saved file is not reproduced exactly")
    text = serialise(generate())
    digest = hashlib.sha256(text.encode()).hexdigest()
    if ap.parse_args().check:
        ok = OUT.read_text("utf-8") == text
        print("reproduced" if ok else "MISMATCH", digest)
        sys.exit(not ok)
    OUT.write_text(text, "utf-8")
    print(f"wrote {text.count(chr(10))} cases, sha256 {digest}")


if __name__ == "__main__":
    main()
