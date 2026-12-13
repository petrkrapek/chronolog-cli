import csv
import json
from collections.abc import Callable
from pathlib import Path

import pytest

from chronolog.cli import main


@pytest.fixture
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("CHRONOLOG_DB", str(tmp_path / "fallback.db"))
    return str(tmp_path / "explicit.db")


@pytest.fixture
def run(capsys: pytest.CaptureFixture[str]) -> Callable[..., str]:
    def invoke(*args: str) -> str:
        code = main(list(args))
        captured = capsys.readouterr()
        assert code == 0, captured.err
        assert captured.err == ""
        return captured.out

    return invoke


def test_lifecycle(db: str, run: Callable[..., str]) -> None:
    assert run("status", "--db", db) == "No session is running.\n"
    assert run("--db", db, "start", "docs", "-t", "work") == "Started session 1: docs\n"
    status = run("status", "--db", db)
    assert "docs" in status and "running" in status and "work" in status
    assert run("start", "build", "--switch", "--db", db) == "Started session 2: build\n"
    status = run("--db", db, "status")
    assert "build" in status and "docs" not in status
    assert run("stop", "--db", db, "-m", "done") == "Stopped session 2: build\n"
    assert run("--db", db, "status") == "No session is running.\n"
    log = run("--db", db, "log")
    assert "done" in log and "docs" in log and "running" not in log
    assert Path(db).is_file()


def test_log_filters(db: str, run: Callable[..., str]) -> None:
    for project, tag, day in [("docs", "work", 1), ("build", "work", 2), ("docs", "home", 3)]:
        run("add", project, "1h", "-t", tag, "--at", f"2024-04-0{day}T12:00", "--db", db)

    def ids(*filters: str) -> list[str]:
        rows = run("log", "--db", db, *filters).splitlines()[2:]
        return [row.split()[0] for row in rows]

    assert ids("--project", "docs") == ["3", "1"]
    assert ids("--tag", "WORK") == ["2", "1"]
    assert ids("--since", "2024-04-02", "--until", "2024-04-02") == ["2"]
    assert ids("--limit", "1") == ["3"]


def test_report_projects_and_delete(db: str, run: Callable[..., str]) -> None:
    assert run("--db", db, "add", "docs", "90m", "-t", "edit", "--at", "2020-01-01T12:00") == (
        "Added session 1: docs\n"
    )
    run("add", "build", "2h", "--db", db, "--at", "2020-01-02T12:00")
    report = run("report", "--db", db, "--period", "all", "--group-by", "tag", "--project", "docs")
    assert [line.split()[:4] for line in report.splitlines()[2:]] == [
        ["edit", "1h", "30m", "100.0%"],
        ["Total", "1h", "30m", "100.0%"],
    ]
    projects = run("projects", "--db", db).splitlines()[2:]
    assert [row.split()[:3] for row in projects] == [["build", "1", "2h"], ["docs", "1", "1h"]]
    assert run("--db", db, "delete", "2") == "Deleted session 2\n"
    assert "build" not in run("projects", "--db", db)


def test_export(db: str, tmp_path: Path, run: Callable[..., str]) -> None:
    run(
        "add", "docs", "1h", "--at", "2024-04-02T12:00Z", "-m", "one, two", "-t", "Edit", "--db", db
    )
    entry = {
        "id": 1,
        "project": "docs",
        "start": "2024-04-02T11:00:00+00:00",
        "end": "2024-04-02T12:00:00+00:00",
        "note": "one, two",
        "tags": ["edit"],
    }
    assert json.loads(run("--db", db, "export", "--format", "json")) == [entry]
    output = tmp_path / "entries.csv"
    assert run("export", "--db", db, "--format", "csv", "--output", str(output)) == ""
    with output.open(encoding="utf-8", newline="") as stream:
        assert list(csv.DictReader(stream)) == [{**entry, "id": "1", "tags": "edit"}]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["stop"], "No session is running."),
        (["delete", "99"], "Session 99 not found"),
        (["add", "docs", "invalid"], "Invalid duration format: 'invalid'"),
        (["start", "other"], "A session is already running."),
    ],
)
def test_domain_errors(
    db: str, capsys: pytest.CaptureFixture[str], args: list[str], message: str
) -> None:
    if args[0] == "start":
        assert main(["--db", db, "start", "docs"]) == 0
        capsys.readouterr()
    assert main([*args, "--db", db]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"Error: {message}\n"
