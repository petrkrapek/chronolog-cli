"""SQLite persistence for chronolog sessions."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import TracebackType

from .models import ProjectSummary, Session, SessionNotFoundError


def resolve_db_path(cli_path: str | None = None) -> Path:
    """Resolve the database location without creating it."""
    path = (
        cli_path
        if cli_path is not None
        else os.environ.get("CHRONOLOG_DB", "~/.local/share/chronolog/chronolog.db")
    )
    return Path(path).expanduser()


def _timestamp(value: datetime) -> str:
    if value.tzinfo is not None:
        value = value.astimezone(UTC)
    return value.isoformat()


_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    start_ts TEXT NOT NULL,
    end_ts TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS session_tags (
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    PRIMARY KEY(session_id, tag)
);
CREATE INDEX IF NOT EXISTS idx_sessions_project ON sessions(project);
CREATE INDEX IF NOT EXISTS idx_sessions_start_ts ON sessions(start_ts);
"""


class Storage:
    """Store sessions and their ordered tags in a local database."""

    def __init__(self, path: str | Path) -> None:
        db_path = Path(path).expanduser()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(db_path)
        try:
            self._db.row_factory = sqlite3.Row
            self._db.execute("PRAGMA foreign_keys = ON")
            self._db.executescript(_SCHEMA)
        except sqlite3.Error:
            self.close()
            raise

    def __enter__(self) -> Storage:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    @staticmethod
    def _fields(session: Session) -> tuple[str, str, str | None, str | None]:
        end = _timestamp(session.end) if session.end is not None else None
        return session.project, _timestamp(session.start), end, session.note

    def _insert_tags(self, session_id: int, tags: tuple[str, ...]) -> None:
        self._db.executemany(
            "INSERT INTO session_tags(session_id, tag) VALUES (?, ?)",
            ((session_id, tag) for tag in tags),
        )

    def add_session(self, session: Session) -> Session:
        with self._db:
            cursor = self._db.execute(
                "INSERT INTO sessions(project, start_ts, end_ts, note) VALUES (?, ?, ?, ?)",
                self._fields(session),
            )
            session_id = cursor.lastrowid
            if session_id is None:
                raise sqlite3.DatabaseError("Missing inserted session ID")
            self._insert_tags(session_id, session.tags)
        return replace(session, id=session_id)

    def _session(self, row: sqlite3.Row) -> Session:
        tags = self._db.execute(
            "SELECT tag FROM session_tags WHERE session_id = ? ORDER BY rowid", (row["id"],)
        )
        return Session(
            id=row["id"],
            project=row["project"],
            start=datetime.fromisoformat(row["start_ts"]),
            end=datetime.fromisoformat(row["end_ts"]) if row["end_ts"] is not None else None,
            note=row["note"],
            tags=tuple(tag[0] for tag in tags),
        )

    def get_session(self, session_id: int) -> Session | None:
        row = self._db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return self._session(row) if row is not None else None

    def get_running(self) -> Session | None:
        row = self._db.execute(
            "SELECT * FROM sessions WHERE end_ts IS NULL ORDER BY start_ts DESC, id DESC LIMIT 1"
        ).fetchone()
        return self._session(row) if row is not None else None

    def update_session(self, session: Session) -> None:
        if session.id is None:
            raise SessionNotFoundError("Cannot update a session without an ID")
        with self._db:
            cursor = self._db.execute(
                "UPDATE sessions SET project = ?, start_ts = ?, end_ts = ?, note = ? WHERE id = ?",
                (*self._fields(session), session.id),
            )
            if not cursor.rowcount:
                raise SessionNotFoundError(f"Session {session.id} not found")
            self._db.execute("DELETE FROM session_tags WHERE session_id = ?", (session.id,))
            self._insert_tags(session.id, session.tags)

    def delete_session(self, session_id: int) -> bool:
        with self._db:
            cursor = self._db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            return cursor.rowcount > 0

    def list_sessions(
        self,
        project: str | None = None,
        tag: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = None,
    ) -> list[Session]:
        sql = "SELECT * FROM sessions"
        filters: list[str] = []
        params: list[str | int] = []
        if project is not None:
            filters.append("project = ?")
            params.append(project)
        if tag is not None:
            filters.append("id IN (SELECT session_id FROM session_tags WHERE tag = ?)")
            params.append(tag)
        if since is not None:
            filters.append("start_ts >= ?")
            params.append(_timestamp(since))
        if until is not None:
            filters.append("start_ts < ?")
            params.append(_timestamp(until))
        if filters:
            sql += " WHERE " + " AND ".join(filters)
        sql += " ORDER BY start_ts DESC, id DESC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        return [self._session(row) for row in self._db.execute(sql, params)]

    def project_summaries(self) -> list[ProjectSummary]:
        summaries: dict[str, ProjectSummary] = {}
        for session in self.list_sessions():
            previous = summaries.get(session.project)
            total = session.duration or timedelta()
            count = 1
            last = session.end or session.start
            if previous is not None:
                total += previous.total
                count += previous.sessions
                if previous.last_activity is not None:
                    last = max(last, previous.last_activity)
            summaries[session.project] = ProjectSummary(session.project, total, count, last)
        return sorted(summaries.values(), key=lambda summary: (-summary.total, summary.project))
