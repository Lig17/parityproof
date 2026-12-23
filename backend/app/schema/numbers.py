"""Exact decimal numbers. Values travel as strings and are computed as Fractions."""
from __future__ import annotations

import re
from fractions import Fraction
from typing import Annotated, Any

from pydantic import BeforeValidator

_PLAIN = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
MAX_ABS = Fraction(10**12)
MAX_DECIMALS = 6


def parse_number(raw: Any) -> str:
    """Return a canonical decimal string, or raise ValueError. Precision is preserved."""
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
        raise ValueError("must be a decimal number")
    text = str(raw).strip().replace("\u2212", "-")
    if len(text) > 40 or not _PLAIN.fullmatch(text) or not text.isascii():
        raise ValueError(f"{text[:40]!r} is not a plain decimal number")
    text = text.replace(",", "").lstrip("+")
    if "." in text and len(text.split(".")[1]) > MAX_DECIMALS:
        raise ValueError(f"at most {MAX_DECIMALS} decimal places are supported")
    if abs(Fraction(text)) > MAX_ABS:
        raise ValueError("magnitude exceeds the supported limit of 10^12")
    return text


Number = Annotated[str, BeforeValidator(parse_number)]


def fmt(value: Fraction) -> str:
    """Exact decimal rendering of a fraction whose denominator divides a power of ten."""
    if value.denominator == 1:
        return str(value.numerator)
    for places in range(1, 13):
        scaled = value * 10**places
        if scaled.denominator == 1:
            digits = str(abs(scaled.numerator)).rjust(places + 1, "0")
            return f"{'-' if value < 0 else ''}{digits[:-places]}.{digits[-places:]}"
    return f"{value.numerator}/{value.denominator}"
