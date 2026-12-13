from datetime import timedelta

import pytest

from chronolog.duration import format_duration, parse_duration
from chronolog.models import DurationError


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("45m", timedelta(minutes=45)),
        ("2.5h", timedelta(hours=2, minutes=30)),
        ("1,5h", timedelta(hours=1, minutes=30)),
        ("90s", timedelta(seconds=90)),
        ("1d2h", timedelta(days=1, hours=2)),
        ("  1 h   30 m  ", timedelta(hours=1, minutes=30)),
        (
            "1 week 2 days 1 Hour 3 MINUTES 5 seconds",
            timedelta(weeks=1, days=2, hours=1, minutes=3, seconds=5),
        ),
    ],
)
def test_parse_duration(text: str, expected: timedelta) -> None:
    assert parse_duration(text) == expected


@pytest.mark.parametrize(
    "text",
    ["", "  ", "42", "1y", "1h?30m", "1hxyz", "0s", "0h0m", "-1h", "1h-30m"],
)
def test_parse_duration_rejects_invalid_input(text: str) -> None:
    with pytest.raises(DurationError):
        parse_duration(text)


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (timedelta(weeks=1, days=2, hours=3, minutes=4, seconds=5), "1w 2d 3h 4m 5s"),
        (timedelta(hours=2, seconds=1), "2h 1s"),
        (timedelta(minutes=90), "1h 30m"),
        (timedelta(milliseconds=125), "0s"),
        (-timedelta(milliseconds=500), "0s"),
        (timedelta(seconds=59, milliseconds=600), "1m"),
        (-timedelta(seconds=124, milliseconds=750), "-2m 5s"),
        (timedelta(), "0s"),
        (-timedelta(minutes=2, seconds=5), "-2m 5s"),
    ],
)
def test_format_duration(delta: timedelta, expected: str) -> None:
    assert format_duration(delta) == expected
