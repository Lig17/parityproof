"""Uploads to a validated dataset, plus a domain suggestion that a person must accept."""
from __future__ import annotations

import io
import json
import re
from fractions import Fraction as F

import pandas as pd
from pydantic import ValidationError

from ..schema.models import MAX_ENTITIES, Dataset, Domain, domain_errors
from ..schema.numbers import fmt, parse_number


class DatasetError(ValueError):
    def __init__(self, message: str, details: list[str] | None = None):
        super().__init__(message)
        self.details = details or []


def messages(exc: ValidationError) -> list[str]:
    return [
        f"{'.'.join(str(p) for p in e['loc']) or 'input'}: {e['msg']}" for e in exc.errors()[:10]]


def from_csv(text: str, meta: dict) -> Dataset:
    try:
        df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, nrows=MAX_ENTITIES + 1,
                         skipinitialspace=True, index_col=False, on_bad_lines="error")
    except Exception as exc:  # pandas raises several parser error types
        raise DatasetError("The CSV could not be parsed.", [str(exc)[:200]]) from exc
    if df.shape[1] != 2:
        raise DatasetError(
            "The CSV needs exactly two columns: category and value.",
            [f"found {df.shape[1]} column(s)"])
    label, value = (str(c).strip() for c in df.columns)
    try:
        parse_number(value)
    except ValueError:
        pass
    else:
        raise DatasetError("The CSV needs a header row.", [f"the first row is {label},{value}"])
    unit = re.search(r"\(([^)]+)\)\s*$", value)
    base = {"category_label": label or "Category"}
    if unit:
        base["unit"] = unit[1]
    points = [{"name": a, "value": b.strip()} for a, b in df.itertuples(index=False)]
    return build({**base, **{k: v for k, v in meta.items() if v}, "points": points,
                  "provenance": "csv"})


def from_json(text: str, meta: dict) -> Dataset:
    try:
        raw = json.loads(text, parse_float=str, parse_int=str)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise DatasetError("The JSON could not be parsed.", [str(exc)[:200]]) from exc
    if isinstance(raw, list):
        raw = {"points": raw}
    if not isinstance(raw, dict):
        raise DatasetError("The JSON must be an object with 'points', or a list of points.")
    raw = {k: v for k, v in raw.items() if k not in ("provenance", "confirmed")}
    return build({**{k: v for k, v in meta.items() if v}, **raw, "provenance": "json"})


def build(raw: dict) -> Dataset:
    try:
        return Dataset.model_validate(raw)
    except ValidationError as exc:
        raise DatasetError("The dataset is not valid.", messages(exc)) from exc


def suggest_domain(ds: Dataset) -> Domain:
    vals = [F(p.value) for p in ds.points]
    places = max((len(p.value.split(".")[1]) if "." in p.value else 0) for p in ds.points)
    step = F(1, 10**places)
    top = max(max(vals), step)
    size = F(10) ** max(len(str(int(top))) - 1, 0)
    high = next(m * size for m in (1, 2, 5, 10, 20) if m * size > top)
    low = F(0) if min(vals) >= 0 else -max(high, F(10) ** len(str(int(-min(vals)))))
    if ds.unit == "%" and low == 0 and top <= 100:
        high = F(100)
    dom = Domain(minimum=fmt(low), maximum=fmt(high), step=fmt(step), unit=ds.unit)
    assert not domain_errors(ds, dom)
    return dom
