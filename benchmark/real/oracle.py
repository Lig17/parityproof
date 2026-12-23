"""Answerability oracle for the real-caption benchmark. Imports neither Z3 nor the application.

Every claim only compares values with each other or with constants. Whether such a set of statements
can be satisfied depends only on the ORDER of the values and constants, so the value grid can be
compressed: keep n grid points on each side of every constant (n = number of categories). The small
integer programs are solved with HiGHS, and each solution is rechecked in exact arithmetic.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from fractions import Fraction as F
from itertools import pairwise

import numpy as np
from scipy.optimize import LinearConstraint, milp

OPS = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
       "=": lambda a, b: a == b}


def expand(c, n) -> list[tuple]:
    """Reduce to: ("b", i, op, v), ("cmp", i, op, j), ("count", total|min, k, op, v), ("rank", ...)."""
    t = c[0]
    if t == "top":
        op, named = (">" if c[1] == "max" else "<"), c[2:]
        return [("cmp", i, op, j) for i in named for j in range(n) if j not in named]
    if t == "tie":
        op, named = (">" if c[1] == "max" else "<"), c[2:]
        return [("cmp", named[0], "=", i) for i in named[1:]] + [
            ("cmp", named[0], op, j) for j in range(n) if j not in named]
    if t == "ap":
        v = F(c[2])
        return [("b", c[1], ">=", v - abs(v) / 10), ("b", c[1], "<=", v + abs(v) / 10)]
    if t == "pr":
        return [("b", c[1], ">", F(c[2]) - F(c[3])), ("b", c[1], "<", F(c[2]) + F(c[3]))]
    if t == "all":
        return [("b", i, c[1], F(c[2])) for i in range(n)]
    if t == "seq":
        return [("cmp", i, c[1], j) for i, j in pairwise(c[2:])]
    if t in ("cnt", "cge"):
        return [("count", t, c[1], c[2], F(c[3]))]
    return [("b", c[1], c[2], F(c[3]))] if t == "b" else [c]


def true_for(c, x) -> bool:
    for a in expand(c, len(x)):
        if a[0] == "b":
            ok = OPS[a[2]](x[a[1]], a[3])
        elif a[0] == "cmp":
            ok = OPS[a[2]](x[a[1]], x[a[3]])
        elif a[0] == "count":
            k = sum(OPS[a[3]](v, a[4]) for v in x)
            ok = k == a[2] if a[1] == "cnt" else k >= a[2]
        else:
            _, kind, pos, i = a
            beyond = sum(v > x[i] if kind == "max" else v < x[i] for v in x)
            ok = beyond == pos - 1 and sum(v == x[i] for v in x) == 1
        if not ok:
            return False
    return True


class Grid:
    def __init__(self, claims, n, lo, hi, step, extra=()):
        self.n, consts = n, {F(lo), F(hi), *map(F, extra)}
        self.atoms = [a for c in claims for a in expand(c, n)]
        for a in self.atoms:
            if a[0] in ("b", "count"):
                consts.add(a[-1])
        m = int((F(hi) - F(lo)) / F(step))
        keep = set()
        for v in consts:
            k = (v - F(lo)) // F(step)
            keep |= {i for i in range(k - n - 1, k + n + 3) if 0 <= i <= m}
        self.values = [F(lo) + i * F(step) for i in sorted(keep)]

    def limit(self, op, v) -> tuple[int, int]:
        """Index range satisfying `value op v`."""
        g, top = self.values, len(self.values) - 1
        return {">": (bisect_right(g, v), top), ">=": (bisect_left(g, v), top), "<": (0, bisect_left(g, v) - 1),
                "<=": (0, bisect_right(g, v) - 1), "=": (bisect_left(g, v), bisect_right(g, v) - 1)}[op]

    def solve(self, more) -> list[F] | None:
        """Values meeting every claim plus the extra atoms, or None if there are none."""
        n, big = self.n, len(self.values)
        rows, low, high, extra = [], [], [], 0
        lo, hi = [0] * n, [big - 1] * n

        def row(coef, a, z):
            rows.append(coef)
            low.append(a)
            high.append(z)

        for a in [*self.atoms, *more]:
            if a[0] == "b":
                p, q = self.limit(a[2], a[3])
                lo[a[1]], hi[a[1]] = max(lo[a[1]], p), min(hi[a[1]], q)
            elif a[0] == "cmp":
                _, i, op, j = a
                row({i: 1, j: -1}, *{">": (1, big), ">=": (0, big), "<": (-big, -1), "<=": (-big, 0), "=": (0, 0)}[op])
            elif a[0] == "count":
                p, q = self.limit(a[3], a[4])
                z = [n + extra + i for i in range(n)]
                extra += n
                for i in range(n):  # z=1 iff the condition holds; it is one-sided, so one cut each way
                    if a[3] in (">", ">="):
                        row({i: 1, z[i]: -big}, p - big, np.inf)
                        row({i: 1, z[i]: -big}, -np.inf, p - 1)
                    else:
                        row({i: 1, z[i]: big}, -np.inf, q + big)
                        row({i: 1, z[i]: big}, q + 1, np.inf)
                row(dict.fromkeys(z, 1), a[2], a[2] if a[1] == "cnt" else n)
            else:
                _, kind, pos, i = a
                s, z = (1 if kind == "max" else -1), {}
                for j in range(n):
                    if j != i:
                        z[j] = n + extra
                        extra += 1
                        row({j: s, i: -s, z[j]: -2 * big}, 1 - 2 * big, np.inf)   # z=1 -> strictly beyond
                        row({j: s, i: -s, z[j]: -2 * big}, -np.inf, -1)           # z=0 -> strictly behind
                row(dict.fromkeys(z.values(), 1), pos - 1, pos - 1)
        if any(p > q for p, q in zip(lo, hi)):
            return None
        size = n + extra
        m = np.zeros((max(len(rows), 1), size))
        for r, coef in enumerate(rows):
            for k, v in coef.items():
                m[r, k] = v
        res = milp(np.zeros(size), integrality=np.ones(size),
                   bounds=(np.array(lo + [0] * extra), np.array(hi + [1] * extra)),
                   constraints=LinearConstraint(m, low or [0], high or [0]))
        if res.status == 2:
            return None
        if res.status != 0:
            raise RuntimeError(res.message)
        return [self.values[int(round(v))] for v in res.x[:n]]


def differing(task, x) -> list[list[tuple]]:
    """Cases that together cover every dataset whose answer differs from that of x."""
    n, t = len(x), task[0]
    if t in ("maximum", "minimum"):
        best = max(x) if t == "maximum" else min(x)
        ge, gt = (">=", ">") if t == "maximum" else ("<=", "<")
        won = [i for i in range(n) if x[i] == best]
        out = [[("cmp", j, ge, k) for k in range(n) if k != j] for j in range(n) if j not in won]
        return out + [[("cmp", j, gt, i)] for i in won for j in won if i != j]
    if t == "ordering":
        _, i, j = task
        now = "=" if x[i] == x[j] else ">" if x[i] > x[j] else "<"
        return [[("cmp", i, op, j)] for op in "<=>" if op != now]
    return [[("b", task[1], op, x[task[1]])] for op in "<>"]


def respond(task, x):
    if task[0] in ("maximum", "minimum"):
        best = max(x) if task[0] == "maximum" else min(x)
        return {i for i in range(len(x)) if x[i] == best}
    if task[0] == "ordering":
        return (x[task[1]] > x[task[2]]) - (x[task[1]] < x[task[2]])
    return x[task[1]]


def label(claims, task, x, lo, hi, step) -> str:
    """determined, ambiguous, contradicted, or unclear (a claim outside the language could matter)."""
    formal = [c for c in claims if c[0] not in ("X", "XF")]
    if ("XF",) in claims or not all(true_for(c, x) for c in formal):
        return "contradicted"
    grid = Grid(formal, len(x), lo, hi, step, extra=x)
    for case in differing(task, x):
        w = grid.solve(case)
        if w is not None:
            if not all(true_for(c, w) for c in formal) or respond(task, w) == respond(task, x):
                raise AssertionError("the oracle's counterexample failed its exact recheck")
            return "unclear" if ("X",) in claims else "ambiguous"
    return "determined"
