"""Command-line interface for chronolog."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from . import __version__, formatting
from .duration import parse_duration
from .models import ChronologError, utc_now
from .service import TimeTrackerService
from .storage import Storage, resolve_db_path

_EXPORTERS = {
    "json": formatting.export_json,
    "csv": formatting.export_csv,
    "markdown": formatting.export_markdown,
}


def _midnight(text: str) -> datetime:
    try:
        day = date.fromisoformat(text)
        if day.isoformat() != text:
            raise ValueError(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a date in YYYY-MM-DD format") from exc
    return datetime.combine(day, time.min, UTC)


def _next_midnight(text: str) -> datetime:
    try:
        return _midnight(text) + timedelta(days=1)
    except OverflowError as exc:
        raise argparse.ArgumentTypeError("end date is out of range") from exc


def _timestamp(text: str) -> datetime:
    try:
        value = datetime.fromisoformat(text)
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise argparse.ArgumentTypeError("expected an ISO datetime") from exc


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--db", metavar="PATH", default=argparse.SUPPRESS)
    parser = argparse.ArgumentParser(prog="chronolog", parents=[common])
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str) -> argparse.ArgumentParser:
        return commands.add_parser(name, parents=[common])

    start = command("start")
    stop = command("stop")
    command("status")
    add = command("add")
    for sub in (start, add):
        sub.add_argument("project")
        sub.add_argument("-t", "--tag", action="append")
    for sub in (start, stop, add):
        sub.add_argument("-m", "--note")
    start.add_argument("--switch", action="store_true")
    add.add_argument("duration")
    add.add_argument("--at", type=_timestamp, metavar="ISO_DATETIME")

    log = command("log")
    report = command("report")
    export = command("export")
    for sub in (log, report, export):
        sub.add_argument("--project")
    for sub in (log, export):
        sub.add_argument("--since", type=_midnight, metavar="YYYY-MM-DD")
        sub.add_argument("--until", type=_next_midnight, metavar="YYYY-MM-DD")
    log.add_argument("--tag")
    log.add_argument("--limit", type=int)
    report.add_argument("--period", choices=("day", "week", "month", "all"), default="week")
    report.add_argument("--group-by", choices=("project", "tag", "day"), default="project")
    export.add_argument("--format", choices=tuple(_EXPORTERS), required=True)
    export.add_argument("--output", type=Path, metavar="FILE")
    command("delete").add_argument("id", type=int)
    command("projects")
    return parser


def _run(args: argparse.Namespace, service: TimeTrackerService) -> None:
    match args.command:
        case "start":
            session = service.start(args.project, args.note, args.tag, args.switch)
            print(f"Started session {session.id}: {session.project}")
        case "stop":
            session = service.stop(args.note)
            print(f"Stopped session {session.id}: {session.project}")
        case "status":
            active = service.status()
            if active is None:
                print("No session is running.")
            else:
                print(formatting.format_sessions_table([active], now=utc_now()))
        case "add":
            duration = parse_duration(args.duration)
            session = service.add(args.project, duration, args.note, args.tag, args.at)
            print(f"Added session {session.id}: {session.project}")
        case "log":
            sessions = service.list_entries(
                args.project, args.tag, args.since, args.until, args.limit
            )
            print(formatting.format_sessions_table(sessions, now=utc_now()))
        case "report":
            print(
                formatting.format_report(service.report(args.period, args.group_by, args.project))
            )
        case "export":
            sessions = service.list_entries(
                project=args.project, since=args.since, until=args.until
            )
            text = _EXPORTERS[args.format](sessions)
            if args.output is None:
                print(text, end="" if text.endswith("\n") else "\n")
            else:
                args.output.write_text(text, encoding="utf-8")
        case "delete":
            service.delete(args.id)
            print(f"Deleted session {args.id}")
        case "projects":
            print(formatting.format_projects_table(service.projects()))


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        with Storage(resolve_db_path(getattr(args, "db", None))) as storage:
            _run(args, TimeTrackerService(storage))
    except ChronologError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0
