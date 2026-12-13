"""Presentation helpers: tables, reports and export formats.

Python 3.11+ standard library only, typed for ``mypy --strict``.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Sequence
from datetime import UTC, datetime

from chronolog.duration import format_duration
from chronolog.models import ProjectSummary, Report, Session

_ELLIPSIS = "…"


def format_timestamp(dt: datetime | None) -> str:
    """Format a datetime as UTC ``YYYY-MM-DD HH:MM``; ``None`` -> ``running``."""
    if dt is None:
        return "running"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%d %H:%M")


def truncate(text: str | None, max_len: int = 30) -> str:
    """Return ``text`` shortened to ``max_len`` chars with an ellipsis."""
    if not text:
        return ""
    if max_len <= 0:
        return ""
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + _ELLIPSIS


def format_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    right_align: set[int] | None = None,
) -> str:
    """Render a simple padded text table.

    Columns listed in ``right_align`` are right-justified, the rest is
    left-justified. Cells are separated by two spaces.
    """
    right = right_align or set()
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            if index < len(widths):
                widths[index] = max(widths[index], len(cell))

    def render(row: Sequence[str]) -> str:
        cells = []
        for index, cell in enumerate(row):
            if index >= len(widths):
                continue
            if index in right:
                cells.append(cell.rjust(widths[index]))
            else:
                cells.append(cell.ljust(widths[index]))
        return "  ".join(cells)

    separator = "  ".join("-" * width for width in widths)
    lines = [render(headers), separator]
    lines.extend(render(row) for row in rows)
    return "\n".join(lines)


def format_sessions_table(
    sessions: Sequence[Session],
    now: datetime | None = None,
) -> str:
    """Render sessions as a table (ID, PROJECT, START, END, DURATION, TAGS, NOTE).

    For running sessions ``END`` is ``running``; ``DURATION`` uses ``now``
    when supplied, otherwise ``running``.
    """
    rows = []
    for session in sessions:
        if session.end is not None:
            duration = format_duration(session.duration)  # type: ignore[arg-type]
        elif now is not None:
            duration = format_duration(now - session.start)
        else:
            duration = "running"
        rows.append(
            [
                str(session.id) if session.id is not None else "-",
                truncate(session.project, 20),
                format_timestamp(session.start),
                format_timestamp(session.end),
                duration,
                ", ".join(session.tags),
                truncate(session.note, 30),
            ]
        )
    return format_table(
        ["ID", "PROJECT", "START", "END", "DURATION", "TAGS", "NOTE"],
        rows,
        right_align={0, 4},
    )


def format_projects_table(projects: Sequence[ProjectSummary]) -> str:
    """Render project summaries (PROJECT, SESSIONS, TOTAL, LAST ACTIVITY)."""
    rows = [
        [
            summary.project,
            str(summary.sessions),
            format_duration(summary.total),
            format_timestamp(summary.last_activity),
        ]
        for summary in projects
    ]
    return format_table(
        ["PROJECT", "SESSIONS", "TOTAL", "LAST ACTIVITY"],
        rows,
        right_align={1, 2},
    )


def format_report(report: Report, bar_width: int = 30) -> str:
    """Render a report table with percentages and ASCII ``#`` bars.

    ``ReportRow.share`` is a fraction in ``[0, 1]``. A final ``Total`` row
    shows the report total with a full-width bar.
    """
    rows = []
    for row in report.rows:
        percent = f"{row.share * 100:.1f}%"
        bar = "#" * round(row.share * bar_width)
        rows.append([row.label, format_duration(row.duration), percent, bar])
    total_share = f"{100.0:.1f}%"
    rows.append(["Total", format_duration(report.total), total_share, "#" * bar_width])
    return format_table(
        ["LABEL", "DURATION", "SHARE", "BAR"],
        rows,
        right_align={1, 2},
    )


def export_json(sessions: Sequence[Session]) -> str:
    """Serialize sessions as a JSON array."""
    payload = [
        {
            "id": session.id,
            "project": session.project,
            "start": session.start.isoformat(),
            "end": session.end.isoformat() if session.end else None,
            "note": session.note,
            "tags": list(session.tags),
        }
        for session in sessions
    ]
    return json.dumps(payload, indent=2, ensure_ascii=False)


def export_csv(sessions: Sequence[Session]) -> str:
    """Serialize sessions as CSV (tags are comma-joined, never empty)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["id", "project", "start", "end", "note", "tags"])
    for session in sessions:
        writer.writerow(
            [
                session.id if session.id is not None else "",
                session.project,
                session.start.isoformat(),
                session.end.isoformat() if session.end else "",
                session.note or "",
                ",".join(session.tags),
            ]
        )
    return buffer.getvalue()


def export_markdown(sessions: Sequence[Session]) -> str:
    """Serialize sessions as a Markdown table."""

    def escape(text: str) -> str:
        return text.replace("|", "\\|")

    rows = []
    for session in sessions:
        rows.append(
            [
                str(session.id) if session.id is not None else "",
                escape(session.project),
                format_timestamp(session.start),
                format_timestamp(session.end),
                escape(truncate(session.note, 30)),
                escape(", ".join(session.tags)),
            ]
        )
    return format_table(
        ["ID", "Project", "Start", "End", "Note", "Tags"],
        rows,
    )
