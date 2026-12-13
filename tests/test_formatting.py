import csv
import io
import json
from datetime import UTC, datetime, timedelta, timezone

import pytest

from chronolog.formatting import (
    export_csv,
    export_json,
    export_markdown,
    format_projects_table,
    format_report,
    format_sessions_table,
    format_table,
    format_timestamp,
    truncate,
)
from chronolog.models import ProjectSummary, Report, ReportRow, Session

START = datetime(2024, 6, 1, 10, tzinfo=UTC)
HOUR = timedelta(hours=1)
DONE = Session(7, "práce", START, START + HOUR, 'one, "two"\nthree', ("x", "y"))
RUNNING = Session(None, "live", START)


def test_format_timestamp() -> None:
    assert format_timestamp(None) == "running"
    assert format_timestamp(datetime(2024, 6, 1, 10, 5, 59)) == "2024-06-01 10:05"
    east = timezone(timedelta(hours=2))
    assert format_timestamp(datetime(2024, 6, 1, 1, tzinfo=east)) == "2024-05-31 23:00"


@pytest.mark.parametrize(
    ("text", "width", "expected"),
    [
        (None, 3, ""),
        ("", 3, ""),
        ("abcd", 0, ""),
        ("abcd", 1, "…"),
        ("abcd", 3, "ab…"),
        ("abc", 3, "abc"),
    ],
)
def test_truncate(text: str | None, width: int, expected: str) -> None:
    assert truncate(text, width) == expected


def test_format_table() -> None:
    assert format_table(["Key", "N"], [["a", "20"], ["long", "3"]], right_align={1}) == (
        "Key    N\n----  --\na     20\nlong   3"
    )


def test_format_sessions_table() -> None:
    done = Session(12, "p" * 21, START, START + HOUR, "n" * 31, ("a", "b"))
    lines = format_sessions_table([done, RUNNING]).splitlines()
    assert lines[0].split() == ["ID", "PROJECT", "START", "END", "DURATION", "TAGS", "NOTE"]
    assert lines[2].split() == [
        "12",
        "p" * 19 + "…",
        "2024-06-01",
        "10:00",
        "2024-06-01",
        "11:00",
        "1h",
        "a,",
        "b",
        "n" * 29 + "…",
    ]
    assert lines[3].split() == ["-", "live", "2024-06-01", "10:00", "running", "running"]
    timed_row = format_sessions_table([RUNNING], now=START + HOUR).splitlines()[2]
    assert timed_row.split() == ["-", "live", "2024-06-01", "10:00", "running", "1h"]


def test_format_projects_table() -> None:
    lines = format_projects_table([ProjectSummary("alpha", 2 * HOUR, 3, START)]).splitlines()
    assert lines[0].split() == ["PROJECT", "SESSIONS", "TOTAL", "LAST", "ACTIVITY"]
    assert lines[2].split() == ["alpha", "3", "2h", "2024-06-01", "10:00"]


def test_format_report_ascii_bars() -> None:
    report = Report(
        "day",
        "project",
        4 * HOUR,
        (
            ReportRow("alpha", 3 * HOUR, 0.75, 2),
            ReportRow("beta", HOUR, 0.25, 1),
        ),
    )
    lines = format_report(report, bar_width=7).splitlines()
    assert lines[0].split() == ["LABEL", "DURATION", "SHARE", "BAR"]
    assert [line.split() for line in lines[2:]] == [
        ["alpha", "3h", "75.0%", "#####"],
        ["beta", "1h", "25.0%", "##"],
        ["Total", "4h", "100.0%", "#######"],
    ]


def test_export_json() -> None:
    assert json.loads(export_json([DONE, RUNNING])) == [
        {
            "id": 7,
            "project": "práce",
            "start": "2024-06-01T10:00:00+00:00",
            "end": "2024-06-01T11:00:00+00:00",
            "note": DONE.note,
            "tags": ["x", "y"],
        },
        {
            "id": None,
            "project": "live",
            "start": "2024-06-01T10:00:00+00:00",
            "end": None,
            "note": None,
            "tags": [],
        },
    ]


def test_export_csv() -> None:
    rows = list(csv.reader(io.StringIO(export_csv([DONE, RUNNING]))))
    assert rows == [
        ["id", "project", "start", "end", "note", "tags"],
        ["7", "práce", "2024-06-01T10:00:00+00:00", "2024-06-01T11:00:00+00:00", DONE.note, "x,y"],
        ["", "live", "2024-06-01T10:00:00+00:00", "", "", ""],
    ]


def test_export_markdown() -> None:
    session = Session(5, "a|b", START, note="x|" + "n" * 29, tags=("x|y", "z"))
    lines = export_markdown([session]).splitlines()
    assert lines[0].split() == ["ID", "Project", "Start", "End", "Note", "Tags"]
    assert len(lines) == 3
    assert lines[2].split() == [
        "5",
        r"a\|b",
        "2024-06-01",
        "10:00",
        "running",
        r"x\|" + "n" * 27 + "…",
        r"x\|y,",
        "z",
    ]
