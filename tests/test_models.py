from datetime import UTC, datetime, timedelta

import pytest

from chronolog.models import Session, ValidationError, normalize_tags, utc_now


def test_running_session_has_no_duration() -> None:
    session = Session(id=1, project="demo", start=datetime(2025, 1, 1, tzinfo=UTC))

    assert session.is_running
    assert session.duration is None


@pytest.mark.parametrize("elapsed", [timedelta(), timedelta(hours=2, minutes=15)])
def test_finished_session_has_elapsed_duration(elapsed: timedelta) -> None:
    start = datetime(2025, 1, 1, 23, tzinfo=UTC)
    session = Session(id=1, project="demo", start=start, end=start + elapsed)

    assert not session.is_running
    assert session.duration == elapsed


def test_normalize_tags_preserves_first_seen_order() -> None:
    tags = iter([" Work ", "API", " work", " Docs", "api "])
    assert normalize_tags(tags) == ("work", "api", "docs")


def test_normalize_tags_without_tags() -> None:
    assert normalize_tags(None) == ()
    assert normalize_tags([]) == ()


@pytest.mark.parametrize("invalid", ["", "  ", "work,home"])
def test_normalize_tags_rejects_invalid_tag(invalid: str) -> None:
    with pytest.raises(ValidationError):
        normalize_tags(["valid", invalid])


def test_utc_now_returns_current_aware_utc_time() -> None:
    before = datetime.now(UTC)
    result = utc_now()
    after = datetime.now(UTC)

    assert result.utcoffset() == timedelta(0)
    assert before <= result <= after
