"""Environment-driven configuration. No secrets are stored or logged."""
from __future__ import annotations

import os
from dataclasses import dataclass

APP_VERSION = "1.0.0"
DEFAULT_MODELS = {"gemini": "gemini-helium", "groq": "openai/gpt-oss-120b", "ollama": "qwen3.5:4b"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc


def _effort() -> str:
    value = os.environ.get("PARITYPROOF_LLM_EFFORT", "medium").strip().lower()
    if value not in ("low", "medium", "high", "xhigh", "max"):
        raise RuntimeError("PARITYPROOF_LLM_EFFORT is not a valid effort level")
    return value


def _budget() -> float | None:
    raw = os.environ.get("PARITYPROOF_LLM_BUDGET_USD", "").strip()
    try:
        value = float(raw) if raw else None
    except ValueError as exc:
        raise RuntimeError("PARITYPROOF_LLM_BUDGET_USD must be a number") from exc
    if value is not None and not 0 <= value < 1e6:
        raise RuntimeError("PARITYPROOF_LLM_BUDGET_USD is out of range")
    return value


@dataclass(frozen=True)
class Settings:
    solver_timeout_ms: int
    max_solver_timeout_ms: int
    max_body_bytes: int
    max_image_bytes: int
    max_concurrent_solves: int
    llm_provider: str
    llm_model: str
    llm_effort: str
    llm_cache_dir: str
    llm_budget_usd: float | None
    llm_ledger: str
    llm_free_tier: bool
    ollama_url: str
    cors_origins: tuple[str, ...]
    static_dir: str
    benchmark_results: str


def get_settings() -> Settings:
    origins = os.environ.get("PARITYPROOF_CORS_ORIGINS", "http://localhost:5173")
    provider = os.environ.get("PARITYPROOF_LLM_PROVIDER", "none").strip().lower()
    return Settings(
        solver_timeout_ms=_int("PARITYPROOF_SOLVER_TIMEOUT_MS", 5000),
        max_solver_timeout_ms=_int("PARITYPROOF_MAX_SOLVER_TIMEOUT_MS", 20000),
        max_body_bytes=_int("PARITYPROOF_MAX_BODY_BYTES", 1_000_000),
        max_image_bytes=_int("PARITYPROOF_MAX_IMAGE_BYTES", 5_000_000),
        max_concurrent_solves=_int("PARITYPROOF_MAX_CONCURRENT_SOLVES", 4),
        llm_provider=provider,
        llm_model=(os.environ.get("PARITYPROOF_LLM_MODEL", "").strip()
                   or DEFAULT_MODELS.get(provider, "claude-opus-5-6")),
        llm_effort=_effort(),
        llm_cache_dir=os.environ.get("PARITYPROOF_LLM_CACHE_DIR", "").strip(),
        llm_budget_usd=_budget(),
        llm_ledger=os.environ.get("PARITYPROOF_LLM_LEDGER", "").strip(),
        llm_free_tier=os.environ.get("PARITYPROOF_LLM_FREE_TIER", "").strip().lower() in ("1", "true", "yes"),
        ollama_url=os.environ.get("PARITYPROOF_OLLAMA_URL", "").strip() or "http://127.0.0.1:11434",
        cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
        static_dir=os.environ.get("PARITYPROOF_STATIC_DIR", ""),
        benchmark_results=os.environ.get("PARITYPROOF_BENCHMARK_RESULTS", ""),
    )
