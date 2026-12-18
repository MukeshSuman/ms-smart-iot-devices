"""SQLite tables."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, DateTime, TypeDecorator, UniqueConstraint
from sqlmodel import Field, SQLModel


class UTCDateTime(TypeDecorator[datetime]):
    """SQLite drops timezones, so store UTC and put the timezone back on read."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        return value.astimezone(UTC).replace(tzinfo=None) if value else None

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        return value.replace(tzinfo=UTC) if value else None


class SafetyProfile(StrEnum):
    HEATER = "heater"
    KEEP_ON = "keep_on"
    NORMAL = "normal"


class Site(SQLModel, table=True):
    __tablename__ = "sites"
    id: int | None = Field(default=None, primary_key=True)
    slug: str = Field(unique=True)
    name: str
    timezone: str = "Asia/Kolkata"


class Device(SQLModel, table=True):
    __tablename__ = "devices"
    id: int | None = Field(default=None, primary_key=True)
    site_id: int = Field(foreign_key="sites.id")
    name: str
    driver: str = "tuya"
    tuya_device_id: str | None = None
    ip: str | None = None
    protocol_version: str | None = None
    # Channel index -> {"switch": DP, "timer": DP or None}, detected when the device is added.
    dp_map: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    # How it is installed: extension, modular or old_board. None until the owner says.
    mount: str | None = None
    last_seen: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # Name of an env var that holds the key, never the key itself. Devices added from the
    # dashboard keep their key in data/device-keys.json instead.
    local_key_env_name: str | None = None
    enabled: bool = True


class Channel(SQLModel, table=True):
    __tablename__ = "channels"
    __table_args__ = (UniqueConstraint("device_id", "index"),)
    id: int | None = Field(default=None, primary_key=True)
    device_id: int = Field(foreign_key="devices.id")
    index: int
    name: str
    appliance_type: str = "other"
    safety_profile: str = SafetyProfile.NORMAL.value
    max_on_minutes: int | None = None
    max_off_minutes: int | None = None
    min_off_minutes: int | None = None
    power_on_state: str | None = None
    # Every time the channel goes ON, the device's own timer is set to this.
    auto_off_minutes: int | None = None
    enabled: bool = True


class ChannelState(SQLModel, table=True):
    """Last state the engine saw. The device is the truth; this is only for comparison."""

    __tablename__ = "channel_states"
    channel_id: int = Field(primary_key=True, foreign_key="channels.id")
    on: bool
    changed_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    countdown_until: datetime | None = Field(default=None, sa_type=UTCDateTime)
    # End time of a timed command, saved BEFORE it is sent. If the engine dies between
    # switching and starting the timer, the next start finds it here and finishes the job.
    intent_until: datetime | None = Field(default=None, sa_type=UTCDateTime)


class StateChange(SQLModel, table=True):
    """One row per real ON/OFF change. Used to work out how long a switch was on.

    A row with unknown=True starts a gap in which nobody could see the switch."""

    __tablename__ = "state_changes"
    id: int | None = Field(default=None, primary_key=True)
    channel_id: int = Field(foreign_key="channels.id", index=True)
    at: datetime = Field(sa_type=UTCDateTime)
    on: bool
    source: str
    unknown: bool | None = None


class Rule(SQLModel, table=True):
    """Automation of a channel. v1 has one ON/OFF sequence per channel."""

    __tablename__ = "rules"
    id: int | None = Field(default=None, primary_key=True)
    channel_id: int = Field(foreign_key="channels.id", unique=True)
    name: str = ""
    type: str = "sequence"
    # {"steps": [{"on": 60}, {"off": 10}], "repeat": 3}; repeat null means until stopped.
    params: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    enabled: bool = False
    created_at: datetime = Field(sa_type=UTCDateTime)


class Schedule(SQLModel, table=True):
    """Daily ON times of a channel. Outside its slots the channel is OFF. One per channel."""

    __tablename__ = "schedules"
    id: int | None = Field(default=None, primary_key=True)
    channel_id: int = Field(foreign_key="channels.id", unique=True)
    # {"slots": [{"start": "21:00", "end": "23:00", "days": [0, 1, 2, 3, 4, 5, 6]}]}
    params: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    enabled: bool = False
    # Start of the slot already acted on, or skipped because someone switched by hand.
    # Kept in the database so a restart does not switch the same slot again.
    handled_start: datetime | None = Field(default=None, sa_type=UTCDateTime)
    error: str | None = None
    created_at: datetime = Field(sa_type=UTCDateTime)


class RuleRun(SQLModel, table=True):
    """Progress of a rule. Kept in the database so a restart continues where it was."""

    __tablename__ = "rule_runs"
    id: int | None = Field(default=None, primary_key=True)
    rule_id: int = Field(foreign_key="rules.id", index=True)
    status: str = "running"  # running, paused, stopped, done
    step: int = 0
    round: int = 0
    step_ends_at: datetime = Field(sa_type=UTCDateTime)
    applied: bool = False  # the switch has confirmed the current step
    error: str | None = None
    started_at: datetime = Field(sa_type=UTCDateTime)
    ended_at: datetime | None = Field(default=None, sa_type=UTCDateTime)


class Event(SQLModel, table=True):
    __tablename__ = "events"
    id: int | None = Field(default=None, primary_key=True)
    ts: datetime = Field(sa_type=UTCDateTime, index=True)
    channel_id: int | None = Field(default=None, foreign_key="channels.id", index=True)
    action: str
    source: str
    details: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    ok: bool = True


class Setting(SQLModel, table=True):
    __tablename__ = "settings"
    key: str = Field(primary_key=True)
    value: str
