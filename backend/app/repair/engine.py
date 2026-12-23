"""Truthful repair: candidate facts from confirmed data, solver-checked, concisely selected."""
from __future__ import annotations

import time
from fractions import Fraction as F

from ..parsing.offline import OfflineParser
from ..schema.models import (
    Addition, AuditRequest, Correction, ParseResult, Point, RepairResponse, Representation, Span,
)
from ..schema.numbers import fmt
from ..solvers.audit import prepare, solve_task, timeout_of, with_ids
from ..solvers.engine import Search
from ..validation.evaluator import classify_trend, holds

SCOPE = (
    "This repair targets only the selected reasoning tasks. It does not establish that the chart "
    "is fully accessible."
)
EXACT_LIMIT = 12
MAX_STATEMENTS = 3
MAX_WORDS = 30
BUDGET_FACTOR = 6  # candidate search may use this many single-solve time limits in total


def candidates(dataset, tasks) -> list[str]:
    """Candidate sentences, all derived from confirmed source values."""
    vals = dataset.values()
    unit = dataset.unit
    q = lambda v: f"{fmt(v)}{'%' if unit == '%' else f' {unit}' if unit else ''}"  # noqa: E731
    verb = "has"
    out: list[str] = []
    for kind, word in ((max, "highest"), (min, "lowest")):
        best = kind(vals.values())
        names = [n for n, v in vals.items() if v == best]
        if len(names) == 1:
            out.append(f"{names[0]} {verb} the {word} value.")
        else:
            out.append(
                f"{', '.join(names[:-1])} and {names[-1]} tied for the {word} value.")
        out.append(f"The {word} value is {q(best)}.")
    out += [f"{n} {verb} {q(v)}." for n, v in vals.items()]
    pairs = {(t.left, t.right) for t in tasks if t.type in ("ordering", "difference")}
    if len(vals) <= 6:
        names = list(vals)
        pairs |= {(a, b) for i, a in enumerate(names) for b in names[i + 1:]
                  if (b, a) not in pairs}
    if any(t.type == "trend" for t in tasks):
        names = list(vals)
        pairs |= {(a, b) for a, b in zip(names, names[1:]) if (b, a) not in pairs}
    for a, b in sorted(pairs, key=lambda p: (dataset.names.index(p[0]), dataset.names.index(p[1]))):
        if vals[a] == vals[b]:
            out.append(f"{a} equals {b}.")
            continue
        hi, lo = (a, b) if vals[a] > vals[b] else (b, a)
        out.append(f"{hi} exceeds {lo}.")
        out.append(f"{hi} exceeds {lo} by {q(vals[hi] - vals[lo])}.")
    phrase = {(">", True): "more than", (">", False): "at most", (">=", True): "at least",
              (">=", False): "less than", ("<", True): "less than", ("<", False): "at least",
              ("<=", True): "at most", ("<=", False): "more than"}
    test = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
            "<": lambda a, b: a < b, "<=": lambda a, b: a <= b}
    for t in tasks:
        if t.type == "threshold":
            ok = test[t.op](vals[t.entity], F(t.value))
            out.append(f"{t.entity} {verb} {phrase[(t.op, ok)]} {q(F(t.value))}.")
    if dataset.ordered:
        every = f"across all {len(vals)} periods"
        sentence = {
            "increasing": f"Values increase {every}.", "decreasing": f"Values decrease {every}.",
            "constant": f"Values remain constant {every}.", "nondecreasing": "Values never decrease.",
            "nonincreasing": "Values never increase."}.get(classify_trend(list(vals.values())))
        if sentence:
            out.append(sentence)
    return list(dict.fromkeys(out))


def validated(dataset, sentences: list[str]) -> list[tuple[str, list]]:
    """Keep a candidate only if its own text parses back to constraints true of the source data."""
    parser, vals, out = OfflineParser(dataset), dataset.values(), []
    for text in sentences:
        r = parser.parse(Representation(alt_text=text))
        if r.unresolved or not r.constraints or not all(holds(c, vals) for c in r.constraints):
            continue
        span = Span(source="repair", start=0, end=len(text), text=text)
        out.append((text, [
            c.model_copy(update={"span": span, "origin": "repair"}) for c in r.constraints]))
    return out


def select(cover: list[set[int]], weight: list[int], goal: set[int]) -> tuple[list[int], str]:
    """Minimum-weight cover: exact dynamic programming for few tasks, greedy otherwise."""
    if len(goal) <= EXACT_LIMIT:
        order = sorted(goal)
        bit = {g: 1 << i for i, g in enumerate(order)}
        masks = [sum(bit[g] for g in c if g in bit) for c in cover]
        full = (1 << len(order)) - 1
        best: dict[int, tuple[tuple[int, int, tuple], tuple]] = {0: ((0, 0, ()), ())}
        for state in range(full + 1):
            if state not in best:
                continue
            (w, k, ids), _ = best[state]
            for i, m in enumerate(masks):
                nxt = state | m
                if nxt == state:
                    continue
                cost = (w + weight[i], k + 1, tuple(sorted((*ids, i))))
                if nxt not in best or cost < best[nxt][0]:
                    best[nxt] = (cost, cost[2])
        if full in best:
            return list(best[full][1]), "exact weighted set cover (dynamic programming)"
        reachable = max(best, key=lambda s: (bin(s).count("1"), [-x for x in best[s][0][:2]]))
        return list(best[reachable][1]), "exact weighted set cover (partial)"
    chosen, left = [], set(goal)
    while left:
        i = max(range(len(cover)), key=lambda j: (len(cover[j] & left) / weight[j], -j))
        if not cover[i] & left:
            break
        chosen.append(i)
        left -= cover[i]
    return sorted(chosen), "greedy weighted set cover"


# Statements are tried for removal in this order, so short qualitative facts are kept.
_DROP_ORDER = ["exact", "difference", "extreme_value", "bound", "tied_extreme", "unique_extreme",
               "compare", "equal", "trend"]


def joint_cover(pool, start: list[int], determined) -> list[int]:
    """An irredundant set of statements for tasks that no single statement resolves.

    Begins with every candidate and drops each one that is not needed. The result has no
    superfluous statement, but is not guaranteed to be the shortest possible combination.
    """
    chosen = list(range(len(pool)))
    if not determined(chosen):
        return start
    keep = set(start)
    order = sorted(
        (i for i in chosen if i not in keep),
        key=lambda i: (_DROP_ORDER.index(pool[i][1][0].type), -len(pool[i][0]), i))
    for i in [*order, *start]:
        trial = [j for j in chosen if j != i]
        if determined(trial):
            chosen = trial
    return chosen


def _facts(c, dataset) -> list[Point]:
    names = c.entities_used() or dataset.names
    if c.type in ("unique_extreme", "tied_extreme"):
        names = dataset.names
    return [p for p in dataset.points if p.name in names]


def _correct(req: AuditRequest, parsed: ParseResult) -> tuple[ParseResult, Representation, list]:
    """Remove false sentences and correct false table rows."""
    vals = req.dataset.values()
    false = [c for c in parsed.constraints if not holds(c, vals)]
    edits: dict[tuple[str, int, int], Correction] = {}
    for c in false:
        key = (c.span.source, c.span.start, c.span.end)
        if c.span.source == "table":
            left = c.span.text.rsplit(",", 1)[0]
            edits[key] = Correction(
                source="table", original=c.span.text, action="replace_row",
                replacement=f"{left},{fmt(vals[c.entity])}",
                reason=f"The source value for {c.entity} is {fmt(vals[c.entity])}.")
        else:
            edits[key] = Correction(
                source=c.span.source, original=c.span.text, action="remove",
                reason="This sentence is false for the source data.")
    texts = {s: req.representation.get(s) for s in ("alt_text", "long_description", "table")}
    for (source, a, b), e in sorted(edits.items(), key=lambda kv: -kv[0][1]):
        texts[source] = texts[source][:a] + e.replacement + texts[source][b:]
    for s in ("alt_text", "long_description"):
        if any(k[0] == s for k in edits):
            texts[s] = " ".join(texts[s].split())
    kept = []
    for c in parsed.constraints:
        e = edits.get((c.span.source, c.span.start, c.span.end))
        if e is None:
            kept.append(c)
        elif e.action == "replace_row":
            kept.append(c.model_copy(update={"value": fmt(vals[c.entity])}))
    return (parsed.model_copy(update={"constraints": kept}), Representation(**texts),
            list(edits.values()))


def full_table(dataset) -> str:
    def cell(s: str) -> str:
        return '"' + s.replace('"', '""') + '"' if any(ch in s for ch in ',"') else s

    unit = f" ({dataset.unit})" if dataset.unit else ""
    head = f"{cell(dataset.category_label)},{cell('Value' + unit)}"
    return "\n".join([head, *[f"{cell(p.name)},{p.value}" for p in dataset.points]])


def repair(req: AuditRequest) -> RepairResponse:
    parsed = prepare(req)
    tasks = with_ids(req.tasks)
    ds, dom, opt = req.dataset, req.domain, req.options
    before = [solve_task(ds, dom, parsed, t, opt) for t in tasks]

    def respond(status, message, **kw) -> RepairResponse:
        base = dict(additions=[], corrections=[], proposed=req.representation, before=before,
                    after=before, selection_method="none", added_words=0, table_recommended=False,
                    candidates_considered=0, scope_note=SCOPE)
        return RepairResponse(status=status, message=message, **(base | kw))

    if all(r.status == "DETERMINED" for r in before):
        return respond("not_needed", "Every selected task is already determined.")
    base, text, corrections = _correct(req, parsed)
    if base.unresolved or any(
        c.origin == "llm_parser" for c in base.constraints) and not base.confirmed:
        return respond(
            "blocked", "Resolve or dismiss the uninterpreted text before requesting a repair.")

    mid = [solve_task(ds, dom, base, t, opt) for t in tasks] if corrections else before
    if any(r.status == "UNVERIFIED" for r in mid):
        return respond("blocked", "The solver could not decide every task within the time limit.",
                       corrections=corrections)
    goal = {i for i, r in enumerate(mid) if r.status == "AMBIGUOUS"}
    pool = validated(ds, candidates(ds, tasks))
    cover, weight = [], []
    deadline = time.monotonic() + BUDGET_FACTOR * timeout_of(opt) / 1000
    for sentence, cons in pool:
        hit = set()
        for i in goal:
            if time.monotonic() > deadline:
                break
            s = Search(ds, dom, [*base.constraints, *cons], timeout_of(opt))
            if s.check(s.enc.answer_changed(tasks[i], F(opt.tolerance)))[0] == "unsat":
                hit.add(i)
        cover.append(hit)
        weight.append(len(sentence.split()))
    chosen, method = select(cover, weight, goal) if goal else ([], "corrections only")

    alone = set().union(*cover) if cover else set()
    if goal - alone:
        def determined(ids: list[int]) -> bool:
            extra = [c for i in ids for c in pool[i][1]]
            for g in goal:
                if time.monotonic() > deadline:
                    return False
                s = Search(ds, dom, [*base.constraints, *extra], timeout_of(opt))
                if s.check(s.enc.answer_changed(tasks[g], F(opt.tolerance)))[0] != "unsat":
                    return False
            return True

        chosen = joint_cover(pool, chosen, determined)
        method += ", then an irredundant joint set for tasks no single statement resolves"

    new = [c for i in chosen for c in pool[i][1]]
    final = base.model_copy(update={"constraints": [*base.constraints, *new]})
    after = [solve_task(ds, dom, final, t, opt) for t in tasks]
    additions = [
        Addition(text=pool[i][0], constraint=pool[i][1][0],
                 supporting_data=_facts(pool[i][1][0], ds),
                 resolves=[tasks[j].id for j in sorted(cover[i])],
                 jointly_resolves=[tasks[j].id for j in sorted(goal - alone)], words=weight[i])
        for i in chosen]
    words = sum(a.words for a in additions)
    joined = " ".join(a.text for a in additions)
    if joined:
        head = text.alt_text.strip()
        if head and head[-1] not in ".!?":
            head += "."
        text = text.model_copy(update={"alt_text": f"{head} {joined}".strip()})
    long = len(additions) > MAX_STATEMENTS or words > MAX_WORDS
    done = all(r.status == "DETERMINED" for r in after)
    late = time.monotonic() > deadline
    return respond(
        "repaired" if done else "partial",
        "Every selected task is determined after repair." if done
        else "Some selected tasks remain undetermined."
        + (" The search ran out of time; a data table would settle every task." if late else ""),
        additions=additions, corrections=corrections, proposed=text, after=after,
        selection_method=method, added_words=words, table_recommended=long,
        table_reason=(
            f"The text repair needs {len(additions)} statements ({words} words). A structured "
            "data table is likely to be easier to navigate." if long else ""),
        candidates_considered=len(pool))
