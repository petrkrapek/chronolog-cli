"""Domain models for the chronolog time tracker.

Python 3.11+ standard library only, typed for ``mypy --strict``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


class ChronologError(Exception):
    """Base class for all chronolog errors."""


class ValidationError(ChronologError):
    """Raised when input data is not valid."""


class DurationError(ChronologError):
    """Raised when a duration cannot be computed (session still running)."""


class SessionNotFoundError(ChronologError):
    """Raised when a referenced session does not exist."""


class SessionAlreadyRunningError(ChronologError):
    """Raised when starting a session while another one is already running."""


class NoActiveSessionError(ChronologError):
    """Raised when stopping a session while none is running."""


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(tz=UTC)


def normalize_tags(tags: Iterable[str] | None) -> tuple[str, ...]:
    """Normalize tags: strip whitespace, lowercase, deduplicate preserving order.

    Raises:
        ValidationError: If a tag is empty or contains a comma.
    """
    if tags is None:
        return ()
    normalized: list[str] = []
    for tag in tags:
        cleaned = tag.strip().lower()
        if not cleaned:
            raise ValidationError("Tags must not be empty.")
        if "," in cleaned:
            raise ValidationError(f"Tag '{cleaned}' must not contain a comma.")
        if cleaned not in normalized:
            normalized.append(cleaned)
    return tuple(normalized)


@dataclass(frozen=True, slots=True)
class Session:
    """A single tracked work session."""

    id: int | None
    project: str
    start: datetime
    end: datetime | None = None
    note: str | None = None
    tags: tuple[str, ...] = ()

    @property
    def is_running(self) -> bool:
        """Return True while the session has no end set."""
        return self.end is None

    @property
    def duration(self) -> timedelta | None:
        """Return elapsed time of the session, or None while it is running."""
        if self.end is None:
            return None
        return self.end - self.start


@dataclass(frozen=True, slots=True)
class ReportRow:
    """One aggregated row of a report."""

    label: str
    duration: timedelta
    share: float
    count: int


@dataclass(frozen=True, slots=True)
class Report:
    """An aggregated report for a time period."""

    period: str
    group_by: str
    total: timedelta
    rows: tuple[ReportRow, ...]


@dataclass(frozen=True, slots=True)
class ProjectSummary:
    """A summary of a single project."""

    project: str
    total: timedelta
    sessions: int
    last_activity: datetime | None
