"""How long a switch was ON and OFF, worked out from its recorded state changes."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.db.models import StateChange


@dataclass(frozen=True)
class Session:
    on: bool | None  # None: the switch was out of contact
    start: datetime
    end: datetime | None  # None: still going on
    seconds: int
    source: str


@dataclass(frozen=True)
class DayUsage:
    day: date
    on_seconds: int
    off_seconds: int
    unknown_seconds: int


def sessions(
    changes: list[StateChange], now: datetime, lost_at: datetime | None = None
) -> list[Session]:
    """Turn changes (oldest first) into ON, OFF and unknown periods.

    lost_at: last contact with a device that is out of contact right now."""
    if lost_at and changes:
        last = changes[-1]
        gap = StateChange(
            channel_id=last.channel_id, at=max(lost_at, last.at), on=last.on,
            source="offline", unknown=True,
        )
        changes = [*changes, gap]
    result = []
    for i, change in enumerate(changes):
        end = changes[i + 1].at if i + 1 < len(changes) else None
        seconds = max(0, round(((end or now) - change.at).total_seconds()))
        on = None if change.unknown else change.on
        result.append(Session(on, change.at, end, seconds, change.source))
    return result


def by_day(periods: list[Session], now: datetime, days: int, zone: ZoneInfo) -> list[DayUsage]:
    """Split periods at local midnight. The newest day comes first."""
    result = []
    today = now.astimezone(zone).date()
    for back in range(days):
        day = today - timedelta(days=back)
        start = datetime.combine(day, time(), zone)
        end = datetime.combine(day + timedelta(days=1), time(), zone)
        totals: dict[bool | None, float] = {True: 0.0, False: 0.0, None: 0.0}
        for period in periods:
            overlap = min(period.end or now, end) - max(period.start, start)
            totals[period.on] += max(0.0, overlap.total_seconds())
        result.append(
            DayUsage(day, round(totals[True]), round(totals[False]), round(totals[None]))
        )
    return result
