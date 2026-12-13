import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from chronolog.models import ProjectSummary, Session, SessionNotFoundError
from chronolog.storage import Storage, resolve_db_path

START = datetime(2024, 1, 8, 9, tzinfo=UTC)
HOUR = timedelta(hours=1)


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Storage]:
    with Storage(tmp_path / "test.db") as db:
        yield db


def test_resolve_db_path_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CHRONOLOG_DB", raising=False)
    assert resolve_db_path() == tmp_path / ".local/share/chronolog/chronolog.db"
    monkeypatch.setenv("CHRONOLOG_DB", "~/env.db")
    assert resolve_db_path() == tmp_path / "env.db"
    assert resolve_db_path("~/cli.db") == tmp_path / "cli.db"
    assert not list(tmp_path.iterdir())


def test_crud_and_tag_cascade(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "test.db"
    original = Session(None, "alpha", START, note="draft", tags=("z", "a"))
    with Storage(path) as db:
        saved = db.add_session(original)
        assert saved.id is not None
        assert db.get_session(saved.id) == replace(original, id=saved.id)
        updated = replace(
            saved,
            project="beta",
            start=START + HOUR,
            end=START + 2 * HOUR,
            note="done",
            tags=("shared", "new"),
        )
        db.update_session(updated)
        other = db.add_session(replace(original, tags=("shared",)))
    with Storage(path) as db:
        assert db.get_session(saved.id) == updated
        assert db.delete_session(saved.id)
        assert db.get_session(saved.id) is None
        assert not db.delete_session(saved.id)
    with closing(sqlite3.connect(path)) as reader:
        assert reader.execute("SELECT session_id, tag FROM session_tags").fetchall() == [
            (other.id, "shared")
        ]


@pytest.mark.parametrize("session_id", [None, 99])
def test_update_missing(store: Storage, session_id: int | None) -> None:
    with pytest.raises(SessionNotFoundError):
        store.update_session(Session(session_id, "missing", START))


def test_get_running(store: Storage) -> None:
    assert store.get_running() is None
    first = store.add_session(Session(None, "first", START))
    second = store.add_session(Session(None, "second", START))
    store.add_session(Session(None, "older", START - HOUR))
    store.add_session(Session(None, "finished", START + HOUR, START + 2 * HOUR))
    assert store.get_running() == second
    store.update_session(replace(second, end=START + HOUR))
    assert store.get_running() == first


def test_list_sessions_filters_and_order(store: Storage) -> None:
    mid = START + HOUR
    last = mid + HOUR
    b = store.add_session(Session(None, "beta", mid, tags=("work",)))
    c = store.add_session(Session(None, "alpha", mid, tags=("other", "work")))
    d = store.add_session(Session(None, "alpha", last))
    a = store.add_session(Session(None, "alpha", START, tags=("work",)))
    assert store.list_sessions() == [d, c, b, a]
    assert store.list_sessions(project="alpha") == [d, c, a]
    assert store.list_sessions(tag="work") == [c, b, a]
    assert store.list_sessions(since=mid) == [d, c, b]
    assert store.list_sessions(until=mid) == [a]
    assert store.list_sessions(limit=2) == [d, c]
    assert store.list_sessions(project="alpha", tag="work", since=mid, until=last, limit=1) == [c]


def test_project_summaries(store: Storage) -> None:
    assert store.project_summaries() == []
    store.add_session(Session(None, "beta", START, START + HOUR))
    store.add_session(Session(None, "alpha", START, START + HOUR))
    store.add_session(Session(None, "alpha", START + 3 * HOUR))
    store.add_session(Session(None, "omega", START, START + HOUR))
    store.add_session(Session(None, "omega", START + HOUR, START + 2 * HOUR))
    assert store.project_summaries() == [
        ProjectSummary("omega", 2 * HOUR, 2, START + 2 * HOUR),
        ProjectSummary("alpha", HOUR, 2, START + 3 * HOUR),
        ProjectSummary("beta", HOUR, 1, START + HOUR),
    ]
