"""Time math for daily schedules. Pure functions: no clock, no device, no database.

A slot is a time of day when the channel should be ON, for example 21:00 to 23:00. An end
at or before the start means the slot crosses midnight (23:00 to 03:00). Days are the days
a slot starts on, Monday = 0, in the site's time zone. Outside every slot the channel is OFF.
"""

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.db.models import Channel, SafetyProfile
from app.safety.policy import LimitError, max_unsafe_minutes

MAX_SLOTS = 12
DAY = 24 * 60
WEEK = 7 * DAY
DAY_NAMES = ["Somvar", "Mangal", "Budh", "Guru", "Shukra", "Shani", "Ravi"]


@dataclass(frozen=True)
class Slot:
    start: time
    end: time
    days: tuple[int, ...]

    @property
    def minutes(self) -> int:
        start = self.start.hour * 60 + self.start.minute
        end = self.end.hour * 60 + self.end.minute
        return (end - start) % DAY or DAY

    def label(self) -> str:
        return f"{self.start:%H:%M}-{self.end:%H:%M}"


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime


def parse(params: dict[str, Any]) -> list[Slot]:
    """Read {"slots": [{"start": "21:00", "end": "23:00", "days": [0, 1, 2, 3, 4, 5, 6]}]}."""
    slots = []
    for raw in params.get("slots", []):
        start, end = _time(raw.get("start")), _time(raw.get("end"))
        days = tuple(sorted(set(raw.get("days") or [])))
        if not days or any(not isinstance(d, int) or not 0 <= d <= 6 for d in days):
            raise LimitError(f"Slot {raw.get('start')}: kam se kam ek din chuno.")
        slots.append(Slot(start, end, days))
    return slots


def check_ranges(ranges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Up to two planned stretches of the day, such as 21:00-07:00. They only guide the owner
    while making slots (the dashboard marks slots outside them); the engine never acts on them.
    """
    if len(ranges) > 2:
        raise LimitError("Zyada se zyada 2 planned time ho sakte hain.")
    minutes: list[set[int]] = []
    for raw in ranges:
        start, end = _time(raw.get("start")), _time(raw.get("end"))
        if start == end:
            raise LimitError("Planned time: shuru aur khatam alag rakho.")
        a, b = start.hour * 60 + start.minute, end.hour * 60 + end.minute
        minutes.append({(a + m) % DAY for m in range((b - a) % DAY)})
    if len(minutes) == 2 and minutes[0] & minutes[1]:
        raise LimitError("Dono planned time ek-doosre par chadh rahe hain.")
    return [
        {"start": r["start"], "end": r["end"], "enabled": bool(r.get("enabled", True))}
        for r in ranges
    ]


def validate(channel: Channel, slots: list[Slot]) -> None:
    """Reject a schedule the safety layer would stop later anyway."""
    if not 1 <= len(slots) <= MAX_SLOTS:
        raise LimitError(f"Schedule mein 1 se {MAX_SLOTS} slot ho sakte hain.")
    if channel.safety_profile == SafetyProfile.KEEP_ON:
        raise LimitError(
            f"{channel.name} hamesha ON rehna chahiye, uska ON/OFF schedule nahi banta."
        )
    for slot in slots:
        if slot.start == slot.end:
            raise LimitError(f"Slot {slot.label()}: shuru aur khatam ka time alag hona chahiye.")
    week = [-1] * WEEK  # which slot is ON in each minute of the week
    for number, slot in enumerate(slots):
        for minute in _minutes(slot):
            if week[minute] not in (-1, number):
                other = slots[week[minute]]
                raise LimitError(
                    f"Slot {slot.label()} aur {other.label()} ek doosre par chadh rahe hain."
                )
            week[minute] = number
    if channel.safety_profile != SafetyProfile.HEATER:
        return
    limit = max_unsafe_minutes(channel) or 0
    rest = channel.min_off_minutes or 0
    for on, length in _runs([m != -1 for m in week]):
        # Slots that touch run as one: 21:00-22:00 and 22:00-23:00 are two hours ON.
        if on and length > limit:
            raise LimitError(
                f"{channel.name}: ek baar mein zyada se zyada {limit} min ON. "
                f"Lambe time ke liye beech mein {rest} min ka gap rakh kar slot todo."
            )
        if not on and length < rest:
            raise LimitError(f"{channel.name}: do slot ke beech kam se kam {rest} min OFF chahiye.")


def windows(slots: list[Slot], zone: ZoneInfo, now: datetime, days: int = 8) -> list[Window]:
    """ON windows from yesterday on, in order, as aware datetimes."""
    today = now.astimezone(zone).date()
    found = []
    for offset in range(-1, days):
        day = today + timedelta(days=offset)
        for slot in slots:
            if day.weekday() in slot.days:
                start = datetime.combine(day, slot.start, zone)
                found.append(Window(start, start + timedelta(minutes=slot.minutes)))
    return sorted(found, key=lambda w: w.start)


def current(slots: list[Slot], zone: ZoneInfo, now: datetime) -> Window | None:
    return next((w for w in windows(slots, zone, now, 1) if w.start <= now < w.end), None)


def upcoming(slots: list[Slot], zone: ZoneInfo, now: datetime) -> Window | None:
    return next((w for w in windows(slots, zone, now) if w.start > now), None)


def _time(text: Any) -> time:
    if not isinstance(text, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", text):
        raise LimitError(f"Time HH:MM mein likho, jaise 21:00 (mila: {text}).")
    return time.fromisoformat(text)


def _minutes(slot: Slot) -> list[int]:
    start = slot.start.hour * 60 + slot.start.minute
    return [(day * DAY + start + m) % WEEK for day in slot.days for m in range(slot.minutes)]


def _runs(week: list[bool]) -> list[tuple[bool, int]]:
    """Lengths of ON and OFF stretches, with the week wrapping round from Sunday to Monday."""
    if all(week) or not any(week):
        return [(week[0], WEEK)]
    first = week.index(not week[0])  # start counting at a change, so no run is split
    turned = week[first:] + week[:first]
    runs: list[tuple[bool, int]] = []
    for value in turned:
        if runs and runs[-1][0] == value:
            runs[-1] = (value, runs[-1][1] + 1)
        else:
            runs.append((value, 1))
    return runs
