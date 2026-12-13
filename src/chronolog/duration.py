"""Parsování a formátování časových dobrok."""

from __future__ import annotations

import re
from datetime import timedelta

from chronolog.models import DurationError

_TOKEN_RE = re.compile(
    r"\s*(\d+(?:[.,]\d+)?)\s*(weeks?|days?|hours?|minutes?|seconds?|[wdhms])\s*",
    re.IGNORECASE,
)

_UNIT_SECONDS: dict[str, float] = {
    "w": 7 * 86400.0,
    "d": 86400.0,
    "h": 3600.0,
    "m": 60.0,
    "s": 1.0,
}


def _unit_key(unit: str) -> str:
    normalized = unit.strip().lower()
    for key in ("w", "d", "h", "m", "s"):
        if normalized.startswith(key):
            return key
    msg = f"Neznámá jednotka: {unit!r}"
    raise DurationError(msg)


def parse_duration(text: str) -> timedelta:
    """Parsuj text jako dobu (např. '1h30m', '2,5h', '1d 2h').

    Podporuje složky w/d/h/m/s i dlouhé tvary (hours, minutes, seconds, ...),
    desetinná čísla s '.' i ',' a mezery mezi složkami. Nulová či záporná
    doba je chybou.
    """
    if not isinstance(text, str):
        raise DurationError("Vstup musí být řetězec.")
    if not text.strip():
        raise DurationError("Prázdný vstup.")

    total = 0.0
    matched = ""
    for match in _TOKEN_RE.finditer(text):
        value_text, unit = match.groups()
        total += float(value_text.replace(",", ".")) * _UNIT_SECONDS[_unit_key(unit)]
        matched += match.group(0)
    if matched.replace(" ", "") != text.replace(" ", ""):
        raise DurationError(f"Neplatný formát doby: {text!r}")
    if total <= 0:
        raise DurationError(f"Nulová nebo záporná doba: {text!r}")
    return timedelta(seconds=total)


def format_duration(delta: timedelta) -> str:
    """Formátuj dobu jako složky, např. '1h 30m'; nula jako '0s'."""
    total = delta.total_seconds()
    sign = "-" if total < 0 else ""
    remaining = abs(total)

    parts: list[str] = []
    for key, length in (("w", 604800.0), ("d", 86400.0), ("h", 3600.0), ("m", 60.0)):
        if remaining >= length:
            count = int(remaining // length)
            remaining -= count * length
            parts.append(f"{count}{key}")
    seconds = round(remaining, 6)
    if seconds > 0 or not parts:
        text = f"{seconds:.6f}".rstrip("0").rstrip(".")
        parts.append(f"{text}s")
    return sign + " ".join(parts)
