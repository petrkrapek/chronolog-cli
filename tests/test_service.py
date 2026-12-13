from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from chronolog.models import (
    NoActiveSessionError,
    ProjectSummary,
    ReportRow,
    SessionAlreadyRunningError,
    SessionNotFoundError,
    ValidationError,
)
from chronolog.service import TimeTrackerService
from chronolog.storage import Storage

NOW = datetime(2024, 5, 15, 12, tzinfo=UTC)  # Wednesday
HOUR = timedelta(hours=1)


@pytest.fixture
def service(tmp_path: Path) -> Iterator[TimeTrackerService]:
    with Storage(tmp_path / "tracker.db") as storage:
        yield TimeTrackerService(storage)


@pytest.mark.parametrize("note", [None, "finished"])
def test_start_status_stop(service: TimeTrackerService, note: str | None) -> None:
    assert service.status() is None
    active = service.start("  docs ", "draft", [" Review ", "review"], now=NOW)
    assert active.id is not None
    assert (active.project, active.tags) == ("docs", ("review",))
    assert (active.start, active.end) == (NOW, None)
    assert service.status() == active

    stopped = service.stop(note=note, now=NOW + HOUR)
    assert stopped == replace(active, end=NOW + HOUR, note=note or "draft")
    assert service.status() is None
    assert service.list_entries() == [stopped]
    with pytest.raises(NoActiveSessionError):
        service.stop(now=NOW + HOUR)


def test_switch(service: TimeTrackerService) -> None:
    first = service.start("docs", now=NOW)
    with pytest.raises(SessionAlreadyRunningError):
        service.start("build", now=NOW + HOUR)
    assert service.list_entries() == [first]

    second = service.start("build", switch=True, now=NOW + HOUR)
    assert second.start == NOW + HOUR
    assert service.status() == second
    assert service.list_entries() == [second, replace(first, end=second.start)]


@pytest.mark.parametrize("at", [None, NOW - HOUR])
def test_add(service: TimeTrackerService, at: datetime | None) -> None:
    end = at or NOW
    entry = service.add(" work ", HOUR, "meeting", [" Team "], at=at, now=NOW)
    assert (entry.start, entry.end) == (end - HOUR, end)
    assert (entry.project, entry.note, entry.tags) == ("work", "meeting", ("team",))
    assert service.list_entries() == [entry]
    assert service.status() is None


@pytest.mark.parametrize("duration", [timedelta(), -HOUR])
def test_add_rejects_nonpositive_duration(service: TimeTrackerService, duration: timedelta) -> None:
    with pytest.raises(ValidationError, match="Duration must be positive"):
        service.add("work", duration, now=NOW)
    assert not service.list_entries()


def test_list_entries(service: TimeTrackerService) -> None:
    old = service.add("a", HOUR, tags=["x"], at=NOW)
    middle = service.add("b", HOUR, tags=["x"], at=NOW + HOUR)
    new = service.add("a", HOUR, tags=["y"], at=NOW + 2 * HOUR)
    assert service.list_entries() == [new, middle, old]
    assert service.list_entries(project="a") == [new, old]
    assert service.list_entries(tag=" X ") == [middle, old]
    assert service.list_entries(since=NOW, until=NOW + HOUR) == [middle]
    assert service.list_entries(limit=1) == [new]


@pytest.mark.parametrize(
    ("period", "hours", "count"), [("day", 1, 1), ("week", 3, 2), ("month", 7, 3), ("all", 15, 4)]
)
def test_report_period(service: TimeTrackerService, period: str, hours: int, count: int) -> None:
    for day, duration in [
        (datetime(2024, 4, 30, 12, tzinfo=UTC), 8),
        (NOW - timedelta(days=10), 4),
        (NOW - timedelta(days=1), 2),
    ]:
        service.add("docs", duration * HOUR, at=day)
    service.start("docs", now=NOW - HOUR)
    report = service.report(period=period, group_by="project", now=NOW)
    assert (report.period, report.group_by, report.total) == (period, "project", hours * HOUR)
    assert report.rows == (ReportRow("docs", hours * HOUR, 1.0, count),)


def test_report_includes_future_completed_sessions_only_in_full_for_all(
    service: TimeTrackerService,
) -> None:
    service.add("docs", 2 * HOUR, at=NOW + HOUR)
    service.add("docs", HOUR, at=NOW + 3 * HOUR)

    report = service.report(period="all", now=NOW)
    assert report.total == 3 * HOUR
    assert report.rows == (ReportRow("docs", 3 * HOUR, 1.0, 2),)
    for period in ("day", "week", "month"):
        assert service.report(period=period, now=NOW).total == HOUR


def test_report_groups_and_clips_at_midnight(service: TimeTrackerService) -> None:
    midnight = NOW.replace(hour=0)
    service.add("docs", 2 * HOUR, tags=["a", "b"], at=midnight + HOUR)
    service.start("build", now=NOW - HOUR)
    tags = service.report("day", "tag", now=NOW)
    assert tags.total == 2 * HOUR
    assert tags.rows == tuple(ReportRow(key, HOUR, 0.5, 1) for key in ("(untagged)", "a", "b"))

    days = service.report("week", "day", project="docs", now=NOW)
    assert days.total == 2 * HOUR
    assert days.rows == (
        ReportRow("2024-05-14", HOUR, 0.5, 1),
        ReportRow("2024-05-15", HOUR, 0.5, 1),
    )


def test_projects_and_delete(service: TimeTrackerService) -> None:
    first = service.add("docs", HOUR, at=NOW)
    service.add("build", 2 * HOUR, at=NOW)
    service.start("docs", now=NOW + HOUR)
    assert service.projects() == [
        ProjectSummary("build", 2 * HOUR, 1, NOW),
        ProjectSummary("docs", HOUR, 2, NOW + HOUR),
    ]
    assert first.id is not None
    assert service.delete(first.id) == first
    assert first not in service.list_entries()
    with pytest.raises(SessionNotFoundError):
        service.delete(first.id)
