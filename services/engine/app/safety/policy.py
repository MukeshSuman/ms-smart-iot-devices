"""Safety decisions as pure functions: no I/O, so every case can be unit-tested.

The device countdown TOGGLES the channel at zero. So a countdown is the failsafe while a
channel is in its unsafe state, and a hazard while it is in its safe state (it would
switch a resting heater back on).
"""

from dataclasses import dataclass

from app.db.models import Channel, SafetyProfile

HEATER_MAX_ON_CAP = 120
KEEP_ON_MAX_OFF_CAP = 60
DEFAULT_HEATER_MAX_ON = 90
# Hard lock after OFF: only stops an accidental OFF-ON double tap.
DEFAULT_HEATER_MIN_OFF = 1
# After that, ON is allowed but the dashboard warns until the appliance had time to cool.
COOL_DOWN_MINUTES = 5
DEFAULT_KEEP_ON_MAX_OFF = 30
TOLERANCE_S = 60
# A device timer may be late by up to about 30 s. Beyond this it has failed.
OVERDUE_S = 120

# What is connected decides the safety profile. Anything not listed is "normal".
TYPE_PROFILES = {
    "heater": SafetyProfile.HEATER,
    "geyser": SafetyProfile.HEATER,
    "heavy": SafetyProfile.HEATER,
    "router": SafetyProfile.KEEP_ON,
}


def profile_for(appliance_type: str) -> SafetyProfile:
    return TYPE_PROFILES.get(appliance_type, SafetyProfile.NORMAL)


class LimitError(Exception):
    """The command would break a safety limit. It is rejected, never adjusted."""


@dataclass(frozen=True)
class SetCountdown:
    seconds: int


@dataclass(frozen=True)
class GoSafe:
    pass


def safe_state(channel: Channel) -> bool | None:
    return {SafetyProfile.HEATER: False, SafetyProfile.KEEP_ON: True}.get(
        SafetyProfile(channel.safety_profile)
    )


def max_unsafe_minutes(channel: Channel) -> int | None:
    """Longest time away from the safe state. The cap holds even if the DB was edited."""
    if channel.safety_profile == SafetyProfile.HEATER:
        return min(channel.max_on_minutes or DEFAULT_HEATER_MAX_ON, HEATER_MAX_ON_CAP)
    if channel.safety_profile == SafetyProfile.KEEP_ON:
        return min(channel.max_off_minutes or DEFAULT_KEEP_ON_MAX_OFF, KEEP_ON_MAX_OFF_CAP)
    return None


def rest_left(channel: Channel, on: bool, in_state_s: float | None) -> int:
    """Seconds a heater must still stay OFF. in_state_s is None if never seen to change."""
    if channel.safety_profile != SafetyProfile.HEATER or on or in_state_s is None:
        return 0
    minutes = channel.min_off_minutes
    rest = (DEFAULT_HEATER_MIN_OFF if minutes is None else minutes) * 60
    return max(0, round(rest - in_state_s))


def cool_left(channel: Channel, on: bool, in_state_s: float | None) -> int:
    """Seconds of the cool-down warning left for a heater that is OFF. Never blocks a command."""
    if channel.safety_profile != SafetyProfile.HEATER or on or in_state_s is None:
        return 0
    return max(0, round(COOL_DOWN_MINUTES * 60 - in_state_s))


def check_command(
    channel: Channel, on: bool, minutes: int | None, current_on: bool, in_state_s: float | None
) -> None:
    """Raise LimitError if the command is not allowed."""
    if not channel.enabled:
        raise LimitError(f"{channel.name} is disabled.")
    safe = safe_state(channel)
    if safe is None:
        return
    word = "ON" if on else "OFF"
    if on == safe:
        if minutes is not None:
            raise LimitError(
                f"{channel.name}: {word} takes no minutes, because the device timer "
                f"would switch it {'OFF' if on else 'ON'} again."
            )
        return
    if minutes is None:
        raise LimitError(f"{channel.name}: minutes are required to turn it {word}.")
    limit = max_unsafe_minutes(channel)
    assert limit is not None
    # Repeating the command must not stretch one run past the limit.
    already = (in_state_s or 0) / 60 if current_on == on else 0
    # One spare minute: a retry of the same command must not fail over a few milliseconds.
    if already + minutes > limit + (1 if already else 0):
        so_far = f" (already {word} for {already:.0f} min)" if already >= 1 else ""
        raise LimitError(f"{channel.name}: at most {limit} min {word} in one run{so_far}.")
    wait = rest_left(channel, current_on, in_state_s)
    if wait:
        raise LimitError(f"{channel.name} is resting. Try again in {-(-wait // 60)} min.")


def failsafe(
    channel: Channel, on: bool, countdown: int, in_state_s: float, planned_left_s: float | None
) -> SetCountdown | GoSafe | None:
    """What must be corrected on the device right now, if anything."""
    safe = safe_state(channel)
    overdue = planned_left_s is not None and planned_left_s < -OVERDUE_S
    if overdue and on != (safe or False):
        return GoSafe()  # the timer should have ended this long ago
    if safe is None:
        return _auto_off(channel, on, countdown, planned_left_s)
    if on == safe:
        return SetCountdown(0) if countdown else None
    limit = max_unsafe_minutes(channel)
    assert limit is not None
    allowed = int(limit * 60 - in_state_s)
    if allowed <= 0:
        return GoSafe()
    if countdown == 0:
        return SetCountdown(min(_planned(channel, planned_left_s) or allowed, allowed))
    if countdown > allowed + TOLERANCE_S:
        return SetCountdown(allowed)
    return None


def _planned(channel: Channel, planned_left_s: float | None) -> int | None:
    """Time the running timer still had, or else a fresh auto-off period."""
    if planned_left_s and planned_left_s >= 1:
        return int(planned_left_s)
    return channel.auto_off_minutes * 60 if channel.auto_off_minutes else None


def _auto_off(
    channel: Channel, on: bool, countdown: int, planned_left_s: float | None
) -> SetCountdown | None:
    if not on:
        return SetCountdown(0) if countdown and channel.auto_off_minutes else None
    if planned_left_s is not None and planned_left_s < 1:
        return None  # ending about now; overdue is handled by the caller
    planned = _planned(channel, planned_left_s)  # also restores a timer that got lost
    return SetCountdown(planned) if countdown == 0 and planned else None


def validate_limits(channel: Channel) -> None:
    """Check edited channel settings, filling in defaults the profile needs."""
    if channel.safety_profile == SafetyProfile.HEATER:
        channel.max_on_minutes = channel.max_on_minutes or DEFAULT_HEATER_MAX_ON
        if channel.min_off_minutes is None:
            channel.min_off_minutes = DEFAULT_HEATER_MIN_OFF
        if channel.max_on_minutes > HEATER_MAX_ON_CAP:
            raise LimitError(f"Heater max ON cannot be above {HEATER_MAX_ON_CAP} min.")
        if (channel.auto_off_minutes or 0) > channel.max_on_minutes:
            raise LimitError(
                f"{channel.name}: auto OFF cannot be above {channel.max_on_minutes} min."
            )
    if channel.safety_profile == SafetyProfile.KEEP_ON:
        channel.max_off_minutes = channel.max_off_minutes or DEFAULT_KEEP_ON_MAX_OFF
        if channel.max_off_minutes > KEEP_ON_MAX_OFF_CAP:
            raise LimitError(f"Keep-on max OFF cannot be above {KEEP_ON_MAX_OFF_CAP} min.")
        if channel.auto_off_minutes:
            raise LimitError(f"{channel.name} must stay ON, so it cannot have auto OFF.")
