"""Exhaustive ground truth for small bounded integer grids.

Independent of the production system: imports nothing from `app`, never uses Z3, and re-implements
constraint and task semantics as vectorised NumPy tests over every dataset in the domain.
"""
from __future__ import annotations

from fractions import Fraction as F
from math import lcm

import numpy as np

MAX_GRID = 200_000


class World:
    """Every dataset in V, as one integer array scaled so that all constants are integers."""

    def __init__(self, names, values, domain, constants=()):
        lo, hi, step = (F(str(domain[k])) for k in ("minimum", "maximum", "step"))
        consts = [F(str(c)) for c in constants]
        self.scale = lcm(2, *[x.denominator for x in (lo, hi, step, *map(lambda v: F(str(v)), values),
                                                      *consts, *[c / 2 for c in consts])])
        self.names = list(names)
        self.at = {n: i for i, n in enumerate(self.names)}
        levels = int((hi - lo) / step) + 1
        n = len(self.names)
        if levels**n > MAX_GRID:
            raise ValueError(f"grid of {levels}^{n} exceeds {MAX_GRID}")
        axis = int(lo * self.scale) + int(step * self.scale) * np.arange(levels, dtype=np.int64)
        self.X = np.stack([g.ravel() for g in np.meshgrid(*[axis] * n, indexing="ij")], axis=1)
        self.D = np.array([[int(F(str(v)) * self.scale) for v in values]], dtype=np.int64)

    def k(self, value) -> int:
        out = F(str(value)) * self.scale
        assert out.denominator == 1
        return int(out)

    @staticmethod
    def op(a, op, b):
        return {">": np.greater, ">=": np.greater_equal, "<": np.less, "<=": np.less_equal}[op](a, b)

    def sat(self, c, X):
        t = c["type"]
        col = lambda n: X[:, self.at[n]]  # noqa: E731
        if t == "exact":
            return col(c["entity"]) == self.k(c["value"])
        if t == "rounded":
            half = self.k(F(str(c["increment"])) / 2)
            return np.abs(col(c["entity"]) - self.k(c["value"])) <= half
        if t == "bound":
            return self.op(col(c["entity"]), c["op"], self.k(c["value"]))
        if t == "all_bound":
            return self.op(X, c["op"], self.k(c["value"])).all(axis=1)
        if t == "count_threshold":
            return self.op(X, c["op"], self.k(c["value"])).sum(axis=1) == c["count"]
        if t == "total":
            return X.sum(axis=1) == self.k(c["value"])
        if t == "compare":
            return self.op(col(c["left"]), c["op"], col(c["right"]))
        if t == "equal":
            return col(c["left"]) == col(c["right"])
        if t == "difference":
            d = col(c["left"]) - col(c["right"])
            return (np.abs(d) if c.get("absolute") else d) == self.k(c["value"])
        if t in ("unique_extreme", "tied_extreme"):
            named = [c["entity"]] if t == "unique_extreme" else c["entities"]
            want = np.isin(np.arange(X.shape[1]), [self.at[n] for n in named])
            return (self.attains(X, c["kind"]) == want).all(axis=1)
        if t == "extreme_value":
            return (X.max(axis=1) if c["kind"] == "max" else X.min(axis=1)) == self.k(c["value"])
        if t == "min_count":
            return np.count_nonzero(self.op(X, c["op"], self.k(c["value"])), axis=1) >= c["count"]
        if t == "rank":
            order = np.argsort(np.argsort(-X if c["kind"] == "max" else X, axis=1, kind="stable"), axis=1)
            i = self.at[c["entity"]]
            alone = (X == X[:, [i]]).sum(axis=1) == 1
            return alone & (order[:, i] == c["rank"] - 1)
        if t == "leading_set":
            inside = np.isin(np.arange(X.shape[1]), [self.at[n] for n in c["entities"]])
            if inside.all():
                return np.ones(len(X), dtype=bool)
            sign = 1 if c["kind"] == "max" else -1
            return (sign * X)[:, inside].min(axis=1) > (sign * X)[:, ~inside].max(axis=1)
        if t in ("trend", "sequence_trend"):
            run = X if t == "trend" else X[:, [self.at[n] for n in c["entities"]]]
            d = np.diff(run, axis=1)
            return {"increasing": d > 0, "decreasing": d < 0, "constant": d == 0,
                    "nondecreasing": d >= 0, "nonincreasing": d <= 0}[c["direction"]].all(axis=1)
        raise ValueError(t)

    @staticmethod
    def attains(X, kind):
        best = X.max(axis=1) if kind == "max" else X.min(axis=1)
        return X == best[:, None]

    def answers(self, task, X):
        """Rows are equal exactly when the task answers are equal."""
        t = task["type"]
        col = lambda n: X[:, [self.at[n]]]  # noqa: E731
        if t == "lookup":
            return col(task["entity"])
        if t in ("maximum", "minimum"):
            return self.attains(X, t[:3]).astype(np.int64)
        if t == "ordering":
            return np.sign(col(task["left"]) - col(task["right"]))
        if t == "difference":
            return col(task["left"]) - col(task["right"])
        if t == "threshold":
            return self.op(col(task["entity"]), task["op"], self.k(task["value"])).astype(np.int64)
        if t == "trend":
            d = np.sign(np.diff(X, axis=1))
            return np.stack([(d == s).any(axis=1) for s in (-1, 0, 1)], axis=1).astype(
                np.int64) * np.where((d > 0).any(axis=1) & (d < 0).any(axis=1), 0, 1)[:, None]
        raise ValueError(t)


def constants(constraints, task):
    out = [c[k] for c in constraints for k in ("value", "increment") if k in c]
    return out + ([task["value"]] if "value" in task else [])


def solve(names, values, domain, constraints, task) -> dict:
    """Label plus, for ambiguous cases, the true minimum L1 distance to a counterexample."""
    w = World(names, values, domain, constants(constraints, task))
    false = [i for i, c in enumerate(constraints) if not w.sat(c, w.D)[0]]
    if false:
        return {"label": "contradictory", "false": false, "min_l1": None}
    ok = np.ones(len(w.X), dtype=bool)
    for c in constraints:
        ok &= w.sat(c, w.X)
    X = w.X[ok]
    differ = (w.answers(task, X) != w.answers(task, w.D)).any(axis=1)
    if not differ.any():
        return {"label": "answerable", "false": [], "min_l1": None}
    best = np.abs(X[differ] - w.D).sum(axis=1).min()
    return {"label": "ambiguous", "false": [], "min_l1": str(F(int(best), w.scale))}


def valid_witness(names, values, domain, constraints, task, witness) -> bool:
    """Is this reported counterexample real, judged against the gold constraints?"""
    w = World(names, values, domain, constants(constraints, task))
    try:
        x = np.array([[w.k(v) for v in witness]], dtype=np.int64)
    except AssertionError:
        return False
    return bool(
        (w.X == x).all(axis=1).any()
        and all(w.sat(c, x)[0] for c in constraints)
        and (w.answers(task, x) != w.answers(task, w.D)).any())
