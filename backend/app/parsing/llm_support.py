"""Support for model calls: output shape checks, a validated cache, and a usage ledger."""
from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import math
import os
import threading
import time
from collections import deque
from pathlib import Path

log = logging.getLogger("parityproof.usage")
PRICES = {  # USD per million input / output tokens, from each provider's price page, December 2026
    "claude-opus-5-6": (4.0, 20.0),
    "gemini-helium": (1.5, 7.5), "gemini-4-hydrogen": (1.5, 7.5), "gemini-3.8-flash": (1.5, 7.5),
    "gemini-3.5-flash-lite": (0.3, 2.5), "gemini-3.1-flash-lite": (0.25, 1.5),
    "openai/gpt-oss-120b": (0.33, 0.71), "openai/gpt-oss-20b": (0.17, 0.36), "qwen/qwen3.8-27b": (0.8, 4.0),
}


def price_of(model: str) -> tuple[float, float] | None:
    return (0.0, 0.0) if model.startswith("ollama/") else PRICES.get(model)
_KINDS = {"object": dict, "array": list, "string": str, "boolean": bool}


class ProviderError(Exception):
    """The provider was reached but returned nothing usable."""


class ProviderUnavailable(Exception):
    """No provider is configured, credentials are missing, or a local model is not running."""


class Rejected(Exception):
    """Internal: the request was refused before any model ran. The cause is the error to report."""


class BudgetExceeded(ProviderError):
    """The next call could exceed the configured spending cap."""


def shape_error(value, schema: dict, at: str = "output") -> str:
    """First violation of the small JSON Schema subset used here, or an empty string."""
    if "anyOf" in schema:
        fits = any(not shape_error(value, s, at) for s in schema["anyOf"])
        return "" if fits else f"{at} fits none of the allowed shapes"
    kind = schema["type"]
    if kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            return f"{at} is not an integer"
    elif not isinstance(value, _KINDS[kind]):
        return f"{at} is not of type {kind}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{at} is not an allowed value"
    if kind == "object":
        if set(value) != set(schema["required"]):
            return f"{at} has missing or extra fields"
        for k, sub in schema["properties"].items():
            if problem := shape_error(value[k], sub, f"{at}.{k}"):
                return problem
    if kind == "array":
        for i, v in enumerate(value):
            if problem := shape_error(v, schema["items"], f"{at}[{i}]"):
                return problem
    return ""


class OutputCache:
    """Validated outputs on disk, keyed by a hash of the whole request. Holds no credentials."""

    def __init__(self, folder: str):
        self.folder = Path(folder)

    @staticmethod
    def key(*parts) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()

    def get(self, key: str, schema: dict) -> tuple[dict, str] | None:
        try:
            saved = json.loads((self.folder / f"{key}.json").read_text("utf-8"))
            out, model = saved["output"], saved["model"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return None if shape_error(out, schema) or not isinstance(model, str) else (out, model)

    def put(self, key: str, output: dict, model: str) -> None:
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.folder / f"{key}.{os.getpid()}.{threading.get_ident()}.tmp"
        tmp.write_text(json.dumps({"model": model, "output": output}), "utf-8")
        tmp.replace(self.folder / f"{key}.json")


class Ledger:
    """Counts tokens and dollars. Logs never include prompts, outputs or keys.

    The worst-case cost of a call is held before it is sent and replaced by the real cost after. If a
    call fails without reporting usage, the held amount stays charged, because it may have been
    billed. With `path`, the total survives restarts and is shared between processes.
    """

    def __init__(self, cap_usd: float | None = None, path: str = "", free: bool = False):
        self.free = free  # the owner has declared a free-tier key with no billing attached
        self.cap, self.calls, self._spent = cap_usd, 0, 0.0
        self.path = Path(path) if path else None
        self.input_tokens = self.output_tokens = self.cache_hits = self.unreported = 0
        self.records: deque = deque(maxlen=5000)
        self._lock = threading.Lock()

    @staticmethod
    def ceiling(model: str, system: str, content: list[dict], schema: dict, max_tokens: int) -> float:
        """Upper estimate: one token per byte of text, 6,000 per image, and the full output limit."""
        price = price_of(model)
        if price is None:
            raise BudgetExceeded(f"No price is recorded for {model}, so the cap cannot be enforced.")
        size = len(system.encode()) + len(json.dumps(schema)) + 2000
        for block in content:
            size += 6000 if block["type"] == "image" else len(json.dumps(block).encode())
        cost_in, cost_out = price
        return (size * cost_in + max_tokens * cost_out) / 1e6

    def _change(self, delta: float, limit: float | None = None) -> float | None:
        """Add to the total under a lock. Returns the new total, or None if it would pass the limit."""
        with self._lock:
            if self.path is None:
                total = self._spent + delta
                if limit is not None and total > limit:
                    return None
                self._spent = total
                return total
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a+", encoding="utf-8") as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                f.seek(0)
                text = f.read().strip()
                try:
                    total = (json.loads(text)["usd"] if text else 0.0) + delta
                    ok = math.isfinite(total)
                except (ValueError, KeyError, TypeError):
                    ok = False
                if not ok:
                    raise BudgetExceeded(f"The spending record {self.path} is damaged. Fix it before more calls.")
                if limit is not None and total > limit:
                    return None
                f.seek(0)
                f.truncate()
                f.write(json.dumps({"usd": round(max(total, 0.0), 8)}))
                f.flush()
                os.fsync(f.fileno())
                return total

    @property
    def spent(self) -> float:
        return self._change(0.0)

    def reserve(self, model, system, content, schema, max_tokens) -> float:
        """Hold the worst-case cost of one call. Raises before anything is sent if it does not fit."""
        if self.free or (self.cap is None and price_of(model) is None):
            return 0.0
        worst = self.ceiling(model, system, content, schema, max_tokens)
        if self._change(worst, self.cap) is None:
            raise BudgetExceeded(
                f"Spending cap of ${self.cap:.2f} reached: ${self.spent:.4f} used or held, and the next "
                f"call could cost up to ${worst:.4f}.")
        return worst

    def release(self, held: float) -> None:
        """Give back a hold for a request the server rejected before running a model."""
        self._change(-held)

    def record(self, model: str, usage=None, cached=False, attempt=1, stop="", held=0.0, seconds=0.0) -> None:
        if cached:
            self.cache_hits += 1
            row = {"model": model, "cached": True}
        else:
            self.calls += 1
            tokens_in = sum(getattr(usage, k, 0) or 0 for k in (
                "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            tokens_out = getattr(usage, "output_tokens", 0) or 0
            if usage is None:
                self.unreported += 1
                cost = held
            else:
                price = (0.0, 0.0) if self.free else price_of(model) or max(PRICES.values())
                cost = (tokens_in * price[0] + tokens_out * price[1]) / 1e6
                self._change(cost - held)
            self.input_tokens += tokens_in
            self.output_tokens += tokens_out
            row = {"model": model, "cached": False, "input_tokens": tokens_in, "stop_reason": stop,
                   "output_tokens": tokens_out, "usd": round(cost, 6), "attempt": attempt,
                   "usage_reported": usage is not None, "seconds": round(seconds, 2)}
        self.records.append(row)
        log.info("model call %s", json.dumps(row))

    def summary(self) -> dict:
        usd = sum(r["usd"] for r in self.records if not r["cached"])
        return {"calls": self.calls, "cache_hits": self.cache_hits, "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens, "usd": round(usd, 6),
                "calls_without_usage": self.unreported}


class SchemaProvider:
    """Schema-checked calls with a bounded resend, a spending cap, usage records and a cache.

    Subclasses implement `_send`, which returns one reply with content, stop_reason, model and usage.
    """

    MAX_TOKENS = 16000

    def __init__(self, model: str, effort: str = "medium", cache_dir: str = "", budget_usd: float | None = None,
                 ledger: Ledger | None = None, max_tokens: int | None = None):
        self.model, self.effort = model, effort
        self.cache = OutputCache(cache_dir) if cache_dir else None
        self.ledger = ledger or Ledger(budget_usd)
        self.max_tokens = max_tokens or self.MAX_TOKENS

    def _send(self, system: str, content: list[dict], schema: dict):
        raise NotImplementedError

    def complete(self, system: str, content: list[dict], schema: dict) -> tuple[dict, str]:
        key = OutputCache.key(self.model, self.effort, system, content, schema)
        if self.cache and (hit := self.cache.get(key, schema)):
            self.ledger.record(hit[1], cached=True)
            return hit
        problem = ""
        for attempt in (1, 2):
            held = self.ledger.reserve(self.model, system, content, schema, self.max_tokens)
            began = time.monotonic()
            try:
                r = self._send(system, content, schema)
            except Rejected as exc:
                self.ledger.release(held)
                raise exc.__cause__ from exc.__cause__.__cause__
            except BaseException:
                self.ledger.record(self.model, None, attempt=attempt, stop="error", held=held)
                raise
            self.ledger.record(r.model, r.usage, attempt=attempt, stop=r.stop_reason, held=held,
                               seconds=time.monotonic() - began)
            if r.stop_reason not in ("end_turn", "schema_enforcement_failed"):
                raise ProviderError(f"The model returned no usable output ({r.stop_reason}).")
            if r.stop_reason == "end_turn":
                text = next((b.text for b in reversed(r.content) if b.type == "text"), "")
                try:
                    out = json.loads(text)
                    problem = shape_error(out, schema)
                except json.JSONDecodeError:
                    problem = "invalid JSON"
                if not problem:
                    if self.cache:
                        self.cache.put(key, out, r.model)
                    return out, r.model
            else:
                problem = r.stop_reason
        raise ProviderError(f"The model returned no usable output twice ({problem}).")
