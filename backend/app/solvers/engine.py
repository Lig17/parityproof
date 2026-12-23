"""Counterexample search with a certified L1 minimum.

Minimality is certified by an UNSAT answer for a strictly smaller distance, found by binary
search, rather than by trusting an optimiser's claim.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from fractions import Fraction as F

import z3

from ..constraints.encoder import Encoder
from ..schema.models import Dataset, Domain


@dataclass
class Outcome:
    status: str  # sat | unsat | unknown
    values: list[F] = field(default_factory=list)
    l1: F = F(0)
    lower_bound: F = F(0)
    minimal: bool = False
    tie_break_complete: bool = False
    unique_scope: bool = False
    checks: int = 0
    reason: str = ""


class _Timeout(Exception):
    pass


class Search:
    def __init__(self, dataset: Dataset, domain: Domain, constraints, timeout_ms: int):
        self.enc = Encoder(dataset, domain)
        self.budget = timeout_ms / 1000
        self.deadline = time.monotonic() + self.budget
        self.checks = 0
        self.reason = ""
        self.solver = z3.Solver(ctx=self.enc.ctx)
        self.solver.add(*self.enc.domain())
        for c in constraints:
            self.solver.add(self.enc.constraint(c))

    def check(self, *assumptions) -> tuple[str, list[int]]:
        """One solver call. Anything other than sat/unsat is unknown."""
        left = int((self.deadline - time.monotonic()) * 1000)
        if left <= 0:
            self.reason = "time budget exhausted"
            return "unknown", []
        self.checks += 1
        self.solver.set("timeout", left)
        self.solver.push()
        try:
            self.solver.add(*assumptions)
            res = self.solver.check()
            if res == z3.sat:
                m = self.solver.model()
                return "sat", [
                    m.eval(k, model_completion=True).as_long() for k in self.enc.k
                ]
            if res == z3.unsat:
                return "unsat", []
            self.reason = self.solver.reason_unknown()
            return "unknown", []
        finally:
            self.solver.pop()

    def _sure(self, *assumptions) -> list[int] | None:
        status, model = self.check(*assumptions)
        if status == "unknown":
            raise _Timeout
        return model if status == "sat" else None

    def run(self, task, tolerance: F = F(0), prefer_unique: bool = False) -> Outcome:
        enc = self.enc
        changed = enc.answer_changed(task, tolerance)
        status, best = self.check(changed)
        if status != "sat":
            return Outcome(status=status, checks=self.checks, reason=self.reason)
        self.solver.add(changed)

        unique = False
        if prefer_unique and task.type in ("maximum", "minimum"):
            cond = enc.unique_alternative(task)
            s, m = self.check(cond)
            if s == "sat":
                best, unique = m, True
                self.solver.add(cond)

        # k_i = k0_i + p_i - n_i with p, n >= 0, so sum(p + n) >= L1 with equality attainable.
        p = [z3.Int(f"p{i}", enc.ctx) for i in range(len(enc.k))]
        n = [z3.Int(f"n{i}", enc.ctx) for i in range(len(enc.k))]
        for k, k0, a, b in zip(enc.k, enc.k0, p, n):
            self.solver.add(k == k0 + a - b, a >= 0, b >= 0)
        total = z3.Sum(p + n)

        def dist(m: list[int]) -> int:
            return sum(abs(a - b) for a, b in zip(m, enc.k0))

        lower, upper = 1, dist(best)
        minimal = tie_done = False
        try:
            while lower < upper:
                mid = (lower + upper) // 2
                m = self._sure(total <= mid)
                if m is None:
                    lower = mid + 1
                else:
                    best, upper = m, dist(m)
            minimal = True
            # The witness is already optimal; do not let cosmetic tie-breaking use the full budget.
            self.deadline = min(self.deadline, time.monotonic() + self.budget / 5)
            self.solver.add(total <= upper)
            best = self._tie_break(best)
            tie_done = True
        except _Timeout:
            pass
        return Outcome(
            status="sat",
            values=[k * enc.step for k in best],
            l1=dist(best) * enc.step,
            lower_bound=lower * enc.step,
            minimal=minimal,
            tie_break_complete=tie_done,
            unique_scope=unique,
            checks=self.checks,
            reason=self.reason,
        )

    def _tie_break(self, best: list[int]) -> list[int]:
        """Fewest changed categories, then lexicographically smallest values in chart order."""
        enc = self.enc

        def moved(m: list[int]) -> int:
            return sum(a != b for a, b in zip(m, enc.k0))

        count = z3.Sum([z3.If(k != k0, 1, 0) for k, k0 in zip(enc.k, enc.k0)])
        lo, hi = 1, moved(best)
        while lo < hi:
            mid = (lo + hi) // 2
            m = self._sure(count <= mid)
            if m is None:
                lo = mid + 1
            else:
                best, hi = m, moved(m)
        self.solver.add(count <= hi)
        span = sum(abs(a - b) for a, b in zip(best, enc.k0))
        for i, k in enumerate(enc.k):
            lo, hi = max(enc.lo, enc.k0[i] - span), best[i]
            while lo < hi:
                mid = (lo + hi) // 2
                m = self._sure(k <= mid)
                if m is None:
                    lo = mid + 1
                else:
                    best, hi = m, m[i]
            self.solver.add(k == hi)
        return best
