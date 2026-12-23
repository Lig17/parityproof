"""Allowlisted translation of typed constraints into Z3 integer arithmetic.

Each value is x = step * k with integer k, so all reasoning is exact. Only the constraint
classes in the schema can reach Z3; there is no path from text to a solver expression.
"""
from __future__ import annotations

from fractions import Fraction as F

import z3

from ..schema.models import Dataset, Domain


class Encoder:
    def __init__(self, dataset: Dataset, domain: Domain):
        self.ctx = z3.Context()  # one context per solve: Z3 contexts are not thread-safe
        self.step = F(domain.step)
        self.names = dataset.names
        self.lo = int(F(domain.minimum) / self.step)
        self.hi = int(F(domain.maximum) / self.step)
        self.k0 = [int(v / self.step) for v in dataset.values().values()]
        self.k = [z3.Int(f"x{i}", self.ctx) for i in range(len(self.names))]
        self.var = dict(zip(self.names, self.k))

    def domain(self) -> list:
        return [z3.And(self.lo <= k, k <= self.hi) for k in self.k]

    def rel(self, expr, op: str, const: F):
        """expr (in step units) OP const, multiplied through to stay in integers."""
        c = const / self.step
        left, right = c.denominator * expr, z3.IntVal(c.numerator, self.ctx)
        if op == "==":
            return left == right
        if op == ">":
            return left > right
        if op == ">=":
            return left >= right
        if op == "<":
            return left < right
        if op == "<=":
            return left <= right
        raise ValueError(f"unsupported operator {op!r}")

    def true(self):
        return z3.BoolVal(True, self.ctx)

    def is_extreme(self, i: int, kind: str):
        return z3.And(
            self.true(),
            *[
                self.k[i] >= other if kind == "max" else self.k[i] <= other
                for j, other in enumerate(self.k)
                if j != i
            ],
        )

    def extreme_set(self, names: set[str], kind: str):
        """The set of entities attaining the extreme is exactly `names`."""
        return z3.And(
            *[
                self.is_extreme(i, kind) == z3.BoolVal(n in names, self.ctx)
                for i, n in enumerate(self.names)
            ]
        )

    def trend(self, direction: str, run: list | None = None):
        run = self.k if run is None else run
        pairs = list(zip(run, run[1:]))
        tests = {
            "increasing": lambda a, b: a < b,
            "decreasing": lambda a, b: a > b,
            "constant": lambda a, b: a == b,
            "nondecreasing": lambda a, b: a <= b,
            "nonincreasing": lambda a, b: a >= b,
        }
        return z3.And(self.true(), *[tests[direction](a, b) for a, b in pairs])

    def constraint(self, c):
        t = c.type
        if t == "exact":
            return self.rel(self.var[c.entity], "==", F(c.value))
        if t == "rounded":
            half = F(c.increment) / 2
            x = self.var[c.entity]
            return z3.And(
                self.rel(x, ">=", F(c.value) - half), self.rel(x, "<=", F(c.value) + half)
            )
        if t == "bound":
            return self.rel(self.var[c.entity], c.op, F(c.value))
        if t == "all_bound":
            return z3.And(*[self.rel(k, c.op, F(c.value)) for k in self.k])
        if t == "count_threshold":
            hits = [z3.If(self.rel(k, c.op, F(c.value)), 1, 0) for k in self.k]
            return z3.Sum(hits) == c.count
        if t == "total":
            return self.rel(z3.Sum(self.k), "==", F(c.value))
        if t == "compare":
            return self.rel(self.var[c.left] - self.var[c.right], c.op, F(0))
        if t == "equal":
            return self.var[c.left] == self.var[c.right]
        if t == "difference":
            d = self.var[c.left] - self.var[c.right]
            same = self.rel(d, "==", F(c.value))
            return z3.Or(same, self.rel(d, "==", -F(c.value))) if c.absolute else same
        if t == "unique_extreme":
            return self.extreme_set({c.entity}, c.kind)
        if t == "tied_extreme":
            return self.extreme_set(set(c.entities), c.kind)
        if t == "extreme_value":
            op = "<=" if c.kind == "max" else ">="
            return z3.And(
                *[self.rel(k, op, F(c.value)) for k in self.k],
                z3.Or(*[self.rel(k, "==", F(c.value)) for k in self.k]),
            )
        if t == "min_count":
            return z3.Sum([z3.If(self.rel(k, c.op, F(c.value)), 1, 0) for k in self.k]) >= c.count
        if t == "rank":
            x = self.var[c.entity]
            others = [k for n, k in self.var.items() if n != c.entity]
            beyond = [z3.If(k > x if c.kind == "max" else k < x, 1, 0) for k in others]
            return z3.And(z3.Sum(beyond) == c.rank - 1, *[k != x for k in others])
        if t == "leading_set":
            rest = [k for n, k in self.var.items() if n not in c.entities]
            return z3.And(self.true(), *[
                self.var[n] > k if c.kind == "max" else self.var[n] < k
                for n in c.entities for k in rest])
        if t == "sequence_trend":
            return self.trend(c.direction, [self.var[n] for n in c.entities])
        if t == "trend":
            return self.trend(c.direction)
        raise ValueError(f"unsupported constraint type {t!r}")

    def answer_changed(self, task, tolerance: F):
        """q(X) differs from q(D)."""
        t = task.type
        base = dict(zip(self.names, self.k0))
        if t in ("lookup", "difference"):
            if t == "lookup":
                expr, orig = self.var[task.entity], base[task.entity]
            else:
                expr = self.var[task.left] - self.var[task.right]
                orig = base[task.left] - base[task.right]
            x0 = orig * self.step
            return z3.Or(
                self.rel(expr, ">", x0 + tolerance), self.rel(expr, "<", x0 - tolerance)
            )
        if t in ("maximum", "minimum"):
            best = (max if t == "maximum" else min)(self.k0)
            names = {n for n, v in base.items() if v == best}
            return z3.Not(self.extreme_set(names, "max" if t == "maximum" else "min"))
        if t == "ordering":
            a, b = self.var[task.left], self.var[task.right]
            a0, b0 = base[task.left], base[task.right]
            return z3.Not(a > b if a0 > b0 else a < b if a0 < b0 else a == b)
        if t == "threshold":
            now = self.rel(self.var[task.entity], task.op, F(task.value))
            c = F(task.value) / self.step
            v = base[task.entity]
            was = {">": v > c, ">=": v >= c, "<": v < c, "<=": v <= c}[task.op]
            return z3.Not(now) if was else now
        if t == "trend":
            up, down = self.trend("nondecreasing"), self.trend("nonincreasing")
            strict_up, strict_down = self.trend("increasing"), self.trend("decreasing")
            flat = self.trend("constant")
            pairs = list(zip(self.k0, self.k0[1:]))
            if all(a == b for a, b in pairs):
                return z3.Not(flat)
            if all(a < b for a, b in pairs):
                return z3.Not(strict_up)
            if all(a > b for a, b in pairs):
                return z3.Not(strict_down)
            if all(a <= b for a, b in pairs):
                return z3.Not(z3.And(up, z3.Not(strict_up), z3.Not(flat)))
            if all(a >= b for a, b in pairs):
                return z3.Not(z3.And(down, z3.Not(strict_down), z3.Not(flat)))
            return z3.Or(up, down)
        raise ValueError(f"unsupported task type {t!r}")

    def unique_alternative(self, task):
        kind = "max" if task.type == "maximum" else "min"
        return z3.Or(*[self.extreme_set({n}, kind) for n in self.names])
