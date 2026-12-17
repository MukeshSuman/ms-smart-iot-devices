"""Time math for ON/OFF cycles. Pure functions: no clock, no device, no database."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.db.models import Channel, SafetyProfile
from app.safety.policy import LimitError, max_unsafe_minutes

MAX_STEP_MINUTES = 720
MAX_PAIRS = 10
# A step that starts later than this was missed (power cut, engine down), not just delayed.
MISSED = timedelta(minutes=2)


@dataclass(frozen=True)
class Step:
    on: bool
    minutes: int


@dataclass(frozen=True)
class Position:
    step: int
    round: int  # counts from 0
    ends_at: datetime


def parse(params: dict[str, Any]) -> list[Step]:
    """Read {"steps": [{"on": 60}, {"off": 10}]}."""
    return [Step(on="on" in s, minutes=s.get("on") or s.get("off") or 0) for s in params["steps"]]


def validate(channel: Channel, steps: list[Step], repeat: int | None) -> None:
    """Reject a plan the safety layer would stop later anyway."""
    if not 2 <= len(steps) <= MAX_PAIRS * 2 or len(steps) % 2:
        raise LimitError(f"A cycle needs 1 to {MAX_PAIRS} pairs of ON and OFF.")
    if any(step.on != (i % 2 == 0) for i, step in enumerate(steps)):
        raise LimitError("Steps must go ON, OFF, ON, OFF.")
    if any(not 1 <= step.minutes <= MAX_STEP_MINUTES for step in steps):
        raise LimitError(f"Each step must be 1 to {MAX_STEP_MINUTES} min.")
    if repeat is not None and repeat < 1:
        raise LimitError("Repeat must be at least 1.")
    limit = max_unsafe_minutes(channel)
    if channel.safety_profile == SafetyProfile.HEATER:
        rest = channel.min_off_minutes or 0
        if any(step.on and step.minutes > limit for step in steps):
            raise LimitError(f"{channel.name}: at most {limit} min ON in one step.")
        if any(not step.on and step.minutes < rest for step in steps):
            raise LimitError(f"{channel.name}: at least {rest} min OFF between runs.")
    if channel.safety_profile == SafetyProfile.KEEP_ON and any(
        not step.on and step.minutes > limit for step in steps
    ):
        raise LimitError(f"{channel.name}: at most {limit} min OFF in one step.")


def advance(
    steps: list[Step], repeat: int | None, current: Position, now: datetime
) -> Position | None:
    """The step that should run now, or None when the plan is finished.

    A normal, slightly late change gives the next step its full length. After a long absence
    the missed steps are skipped, so the plan is where the clock says it should be."""
    late = now - current.ends_at > MISSED
    step, round_, ends_at = current.step, current.round, current.ends_at
    while ends_at <= now:
        step += 1
        if step == len(steps):
            step, round_ = 0, round_ + 1
            if repeat is not None and round_ >= repeat:
                return None
        start = ends_at if late else now
        ends_at = start + timedelta(minutes=steps[step].minutes)
    return Position(step, round_, ends_at)
