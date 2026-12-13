"""Session lifecycle and reporting for chronolog."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import replace
from datetime import datetime, timedelta

from .models import (
    NoActiveSessionError,
    ProjectSummary,
    Report,
    ReportRow,
    Session,
    SessionAlreadyRunningError,
    SessionNotFoundError,
    ValidationError,
    normalize_tags,
    utc_now,
)
from .storage import Storage


def _project_name(project: str) -> str:
    name = project.strip()
    if not name:
        raise ValidationError("Project must not be empty.")
    return name


def _period_start(period: str, now: datetime) -> datetime | None:
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "day":
        return midnight
    if period == "week":
        return midnight - timedelta(days=midnight.weekday())
    if period == "month":
        return midnight.replace(day=1)
    if period == "all":
        return None
    raise ValidationError(f"Unknown report period: {period}")


def _groups(
    session: Session, group_by: str, start: datetime, end: datetime
) -> Iterator[tuple[str, timedelta]]:
    if group_by == "project":
        yield session.project, end - start
    elif group_by == "tag":
        for tag in session.tags or ("(untagged)",):
            yield tag, end - start
    else:
        while start.date() < end.date():
            boundary = start.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
            yield start.date().isoformat(), boundary - start
            start = boundary
        if start < end:
            yield start.date().isoformat(), end - start


class TimeTrackerService:
    def __init__(self, storage: Storage) -> None:
        self._storage = storage

    def start(
        self,
        project: str,
        note: str | None = None,
        tags: Iterable[str] | None = None,
        switch: bool = False,
        now: datetime | None = None,
    ) -> Session:
        session = Session(
            None, _project_name(project), now or utc_now(), note=note, tags=normalize_tags(tags)
        )
        if self.status() is not None:
            if not switch:
                raise SessionAlreadyRunningError("A session is already running.")
            self.stop(now=session.start)
        return self._storage.add_session(session)

    def stop(self, note: str | None = None, now: datetime | None = None) -> Session:
        session = self.status()
        if session is None:
            raise NoActiveSessionError("No session is running.")
        end = now or utc_now()
        if end < session.start:
            raise ValidationError("Session end precedes its start.")
        stopped = replace(session, end=end, note=session.note if note is None else note)
        self._storage.update_session(stopped)
        return stopped

    def status(self) -> Session | None:
        return self._storage.get_running()

    def add(
        self,
        project: str,
        duration: timedelta,
        note: str | None = None,
        tags: Iterable[str] | None = None,
        at: datetime | None = None,
        now: datetime | None = None,
    ) -> Session:
        if duration <= timedelta():
            raise ValidationError("Duration must be positive.")
        end = at or now or utc_now()
        session = Session(
            None, _project_name(project), end - duration, end, note, normalize_tags(tags)
        )
        return self._storage.add_session(session)

    def list_entries(
        self,
        project: str | None = None,
        tag: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = None,
    ) -> list[Session]:
        return self._storage.list_sessions(
            project, tag.strip().lower() if tag else tag, since, until, limit
        )

    def report(
        self,
        period: str = "week",
        group_by: str = "project",
        project: str | None = None,
        now: datetime | None = None,
    ) -> Report:
        cutoff = now or utc_now()
        since = _period_start(period, cutoff)
        if group_by not in {"project", "tag", "day"}:
            raise ValidationError(f"Unknown report grouping: {group_by}")

        total = timedelta()
        durations: defaultdict[str, timedelta] = defaultdict(timedelta)
        counts: defaultdict[str, int] = defaultdict(int)
        until = cutoff if since is not None else None
        for session in self.list_entries(project=project, until=until):
            start = session.start
            end = session.end or cutoff
            if since is not None:
                start = max(start, since)
                end = min(end, cutoff)
            if start >= end:
                continue
            total += end - start
            for label, duration in _groups(session, group_by, start, end):
                durations[label] += duration
                counts[label] += 1
        rows = tuple(
            ReportRow(label, duration, duration / total, counts[label])
            for label, duration in sorted(durations.items(), key=lambda item: (-item[1], item[0]))
        )
        return Report(period, group_by, total, rows)

    def delete(self, session_id: int) -> Session:
        session = self._storage.get_session(session_id)
        if session is None or not self._storage.delete_session(session_id):
            raise SessionNotFoundError(f"Session {session_id} not found")
        return session

    def projects(self) -> list[ProjectSummary]:
        return self._storage.project_summaries()
