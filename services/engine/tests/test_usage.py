from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from app.db.models import StateChange
from app.usage import by_day, sessions


def change(on: bool, *at: int) -> StateChange:
    return StateChange(channel_id=1, on=on, at=datetime(2026, 1, *at, tzinfo=UTC), source="ui")


def test_usage_is_split_at_indian_midnight():
    # 18:00 to 19:00 UTC is 23:30 to 00:30 IST.
    changes = [change(False, 1, 17, 30), change(True, 1, 18, 0), change(False, 1, 19, 0)]
    now = datetime(2026, 1, 1, 20, 0, tzinfo=UTC)
    periods = sessions(changes, now)
    assert [p.seconds for p in periods] == [1800, 3600, 3600]
    assert periods[-1].end is None
    today, yesterday = by_day(periods, now, 2, ZoneInfo("Asia/Kolkata"))
    assert (today.on_seconds, today.off_seconds) == (1800, 3600)
    assert (yesterday.on_seconds, yesterday.off_seconds) == (1800, 1800)


def test_time_out_of_contact_is_not_counted():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    lost = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    periods = sessions([change(True, 1, 9, 0)], now, lost)
    assert [(p.on, p.seconds) for p in periods] == [(True, 3600), (None, 7200)]
    (today,) = by_day(periods, now, 1, ZoneInfo("Asia/Kolkata"))
    assert (today.on_seconds, today.off_seconds, today.unknown_seconds) == (3600, 0, 7200)
