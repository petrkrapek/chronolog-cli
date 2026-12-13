"""Parse and format durations."""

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
    msg = f"Unknown duration unit: {unit!r}"
    raise DurationError(msg)


def parse_duration(text: str) -> timedelta:
    """Parse a positive duration such as '1h30m', '2,5h', or '1 day 2 hours'.

    Units can be abbreviated (w/d/h/m/s) or spelled out. Components may be
    separated by whitespace and may use either a decimal point or a comma.
    """
    if not isinstance(text, str):
        raise DurationError("Duration must be a string.")
    if not text.strip():
        raise DurationError("Duration must not be empty.")

    total = 0.0
    matched = ""
    for match in _TOKEN_RE.finditer(text):
        value_text, unit = match.groups()
        total += float(value_text.replace(",", ".")) * _UNIT_SECONDS[_unit_key(unit)]
        matched += match.group(0)
    if matched.replace(" ", "") != text.replace(" ", ""):
        raise DurationError(f"Invalid duration format: {text!r}")
    if total <= 0:
        raise DurationError(f"Duration must be positive: {text!r}")
    return timedelta(seconds=total)


def format_duration(delta: timedelta) -> str:
    """Format a duration to the nearest second, e.g. '1h 30m' or '0s'."""
    total = delta.total_seconds()
    remaining = round(abs(total))
    if remaining == 0:
        return "0s"
    sign = "-" if total < 0 else ""

    parts: list[str] = []
    for key, length in (("w", 604800), ("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        count, remaining = divmod(remaining, length)
        if count:
            parts.append(f"{count}{key}")
    return sign + " ".join(parts)
