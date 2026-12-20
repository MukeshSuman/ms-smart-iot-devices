"""Runs ON/OFF cycles and daily schedules.

Every command goes through ControlService, so limits and device timers always apply. An ON
step or slot is switched OFF by the timer inside the device. Only the next ON needs this engine.
A channel has at most one of them running: starting one stops the other.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from math import ceil, floor
from typing import Any
from zoneinfo import ZoneInfo

from sqlmodel import Session, col, select

from app import heartbeat
from app.db.models import Channel, Device, Rule, RuleRun, Schedule, Site
from app.drivers.base import DriverError
from app.safety.policy import LimitError, max_unsafe_minutes, safe_state
from app.scheduler import plan, timetable
from app.service import ControlService, NotFoundError

log = logging.getLogger(__name__)
TICK_S = 2
# The device timer ends at the same moment as the step. Sending a command right then could
# cross with its toggle, so let the device finish first. Real ones can be some seconds late.
SETTLE = timedelta(seconds=10)
RETRY = timedelta(seconds=15)
# Switched ON by hand this close before a slot: stay ON and run on through the slot.
JOIN_BEFORE = timedelta(hours=2)
JOIN_REFUSED_WAIT = timedelta(minutes=5)  # a refused join is not retried every tick


class Scheduler:
    def __init__(self, service: ControlService) -> None:
        self._service = service
        self._db = service.db
        self._retry_at: dict[int, datetime] = {}
        self._schedule_retry_at: dict[int, datetime] = {}
        self._ticking = asyncio.Lock()
        service.on_manual_change = self.pause_channel

    # --- used by the API ---

    def save(
        self, channel_id: int, steps: list[dict[str, int]], repeat: int | None
    ) -> Rule:
        """Create or replace the cycle of a channel. A running one is stopped first."""
        params = {"steps": steps, "repeat": repeat}
        with Session(self._db, expire_on_commit=False) as db:
            channel = db.get(Channel, channel_id)
            if channel is None:
                raise NotFoundError("Channel not found")
            plan.validate(channel, plan.parse(params), repeat)
            if not self._service.has_timer(channel):
                raise LimitError(f"{channel.name}: this device has no built-in timer.")
            rule = self._rule(db, channel_id) or Rule(
                channel_id=channel_id, created_at=self._service.now()
            )
            rule.params, rule.enabled = params, False
            db.add(rule)
            db.flush()
            self._end_runs(db, rule)
            db.commit()
        return rule

    def start(self, rule_id: int) -> None:
        with Session(self._db) as db:
            rule = db.get(Rule, rule_id)
            if rule is None:
                raise NotFoundError("Rule not found")
            now = self._service.now()
            steps = plan.parse(rule.params)
            self._end_runs(db, rule)
            rule.enabled = True
            schedule = self._schedule(db, rule.channel_id)
            if schedule:
                schedule.enabled = False
            ends_at = now + timedelta(minutes=steps[0].minutes)
            db.add(RuleRun(rule_id=rule_id, started_at=now, step_ends_at=ends_at))
            db.commit()
        self._retry_at.pop(rule_id, None)

    def stop(self, rule_id: int) -> None:
        with Session(self._db) as db:
            rule = db.get(Rule, rule_id)
            if rule is None:
                raise NotFoundError("Rule not found")
            rule.enabled = False
            self._end_runs(db, rule)
            db.commit()

    def pause_channel(self, channel_id: int, on: bool = False) -> None:
        """Someone switched by hand. A cycle pauses until it is started again.

        Schedule: OFF during a slot skips that slot. ON during a slot joins it again, so the slot's
        end still switches it OFF. ON before a slot is joined to that slot by _follow_schedule.
        """
        with Session(self._db) as db:
            rule = self._rule(db, channel_id)
            run = self._run(db, rule.id) if rule else None
            if run and run.status == "running":
                run.status = "paused"
            schedule = self._schedule(db, channel_id)
            if schedule and schedule.enabled:
                slots = timetable.parse(schedule.params)
                window = timetable.current(slots, self._zone(db, channel_id), self._service.now())
                if window:
                    schedule.handled_start = None if on else window.start
            db.commit()

    def save_schedule(
        self,
        channel_id: int,
        slots: list[dict[str, Any]],
        ranges: list[dict[str, Any]] | None = None,
    ) -> Schedule:
        """Create or replace the schedule of a channel. It is saved switched off."""
        params = {"slots": slots, "ranges": timetable.check_ranges(ranges or [])}
        with Session(self._db, expire_on_commit=False) as db:
            channel = db.get(Channel, channel_id)
            if channel is None:
                raise NotFoundError("Channel not found")
            timetable.validate(channel, timetable.parse(params))
            if not self._service.has_timer(channel):
                raise LimitError(f"{channel.name}: this device has no built-in timer.")
            schedule = self._schedule(db, channel_id) or Schedule(
                channel_id=channel_id, created_at=self._service.now()
            )
            schedule.params, schedule.enabled, schedule.error = params, False, None
            db.add(schedule)
            db.commit()
        return schedule

    def start_schedule(self, schedule_id: int) -> None:
        """A slot that is already running is switched ON for the time it has left."""
        with Session(self._db) as db:
            schedule = db.get(Schedule, schedule_id)
            if schedule is None:
                raise NotFoundError("Schedule not found")
            rule = self._rule(db, schedule.channel_id)
            if rule:
                rule.enabled = False
                self._end_runs(db, rule)
            schedule.enabled, schedule.handled_start, schedule.error = True, None, None
            db.commit()
        self._schedule_retry_at.pop(schedule_id, None)

    def stop_schedule(self, schedule_id: int) -> None:
        """Leaves the switch as it is. A slot that is ON ends on the timer inside the device."""
        with Session(self._db) as db:
            schedule = db.get(Schedule, schedule_id)
            if schedule is None:
                raise NotFoundError("Schedule not found")
            schedule.enabled = False
            db.commit()

    def view_schedule(self, channel_id: int) -> dict[str, Any] | None:
        with Session(self._db) as db:
            schedule = self._schedule(db, channel_id)
            if schedule is None:
                return None
            zone = self._zone(db, channel_id)
        now = self._service.now()
        slots = timetable.parse(schedule.params)
        window = timetable.current(slots, zone, now)
        following = timetable.upcoming(slots, zone, now)

        def out(w: timetable.Window | None) -> dict[str, str] | None:
            return {"start": w.start.isoformat(), "end": w.end.isoformat()} if w else None

        return {
            "id": schedule.id,
            "slots": schedule.params["slots"],
            "ranges": schedule.params.get("ranges", []),
            "enabled": schedule.enabled,
            "error": schedule.error,
            "current": out(window),
            "next": out(following),
            # In a slot that was acted on or skipped. With the channel OFF it was skipped.
            "handled": bool(window and schedule.handled_start == window.start),
        }

    def view(self, channel_id: int) -> dict[str, Any] | None:
        """What the dashboard shows for a channel."""
        with Session(self._db) as db:
            rule = self._rule(db, channel_id)
            if rule is None:
                return None
            run = self._run(db, rule.id)
            left = (run.step_ends_at - self._service.now()).total_seconds() if run else 0
            return {
                "id": rule.id,
                "steps": rule.params["steps"],
                "repeat": rule.params["repeat"],
                "status": run.status if run else "stopped",
                "error": run.error if run else None,
                "step": run.step if run else None,
                "round": run.round if run else None,
                "applied": bool(run and run.applied),
                "step_seconds_left": max(0, round(left)),
            }

    # --- the loop ---

    async def run_forever(self) -> None:
        while True:
            heartbeat.beat("scheduler")
            try:
                await self.tick()
            except Exception:
                log.exception("Scheduler tick failed; retrying")  # it must never die
            await asyncio.sleep(TICK_S)

    async def tick(self) -> None:
        # The API also ticks when a cycle starts; two at once would send commands twice.
        async with self._ticking:
            with Session(self._db) as db:
                ids = db.exec(select(RuleRun.id).where(RuleRun.status == "running")).all()
            for run_id in ids:
                heartbeat.beat("scheduler")
                try:
                    await self._advance(run_id)
                except Exception:  # one broken cycle must not stop the others
                    log.exception("Cycle run %s failed; retrying", run_id)
            with Session(self._db) as db:
                ids = db.exec(select(Schedule.id).where(col(Schedule.enabled))).all()
            for schedule_id in ids:
                heartbeat.beat("scheduler")
                try:
                    await self._follow_schedule(schedule_id)
                except Exception:
                    log.exception("Schedule %s failed; retrying", schedule_id)

    async def _follow_schedule(self, schedule_id: int) -> None:
        """At the start of a slot, switch ON with the device timer set to the slot's end."""
        now = self._service.now()
        if now < self._schedule_retry_at.get(schedule_id, now):
            return
        with Session(self._db, expire_on_commit=False) as db:
            schedule = db.get(Schedule, schedule_id)
            if schedule is None or not schedule.enabled:
                return
            channel = db.get(Channel, schedule.channel_id)
            zone = self._zone(db, schedule.channel_id)
        slots = timetable.parse(schedule.params)
        window = timetable.current(slots, zone, now)
        if window is None:
            await self._join_next(schedule_id, channel, slots, zone, now)
            return
        if schedule.handled_start == window.start:
            return
        end = self._merged_end(slots, zone, now, window)
        if floor((end - now).total_seconds() / 60) < 1:  # never past the slot's end
            self._update_schedule(schedule_id, window.start, None)
            return
        status = await self._service.refresh(channel.device_id)
        if not status.online:
            self._schedule_retry_at[schedule_id] = now + RETRY
            return
        view = self._service.channel_view(channel)
        if view["rest_seconds"]:
            self._schedule_retry_at[schedule_id] = now + RETRY  # a heater starts after its rest
            return
        minutes = self._run_for(channel, view, end, now)
        if minutes is None:  # already ON with a timer to the end, or a heater at its max ON
            self._update_schedule(schedule_id, window.start, None)
            return
        try:
            await self._service.switch(channel.id, True, minutes, f"rule:schedule-{schedule_id}")
        except LimitError as exc:
            self._update_schedule(schedule_id, window.start, str(exc))  # skip this slot only
            return
        except DriverError:
            self._schedule_retry_at[schedule_id] = now + RETRY
            return
        self._update_schedule(schedule_id, window.start, None)

    async def _join_next(
        self,
        schedule_id: int,
        channel: Channel,
        slots: list[timetable.Slot],
        zone: ZoneInfo,
        now: datetime,
    ) -> None:
        """Between slots: a channel switched ON by hand shortly before the next slot stays ON
        and runs on to that slot's end, instead of going OFF just before the slot starts."""
        following = timetable.upcoming(slots, zone, now)
        if following is None or following.start - now > JOIN_BEFORE:
            return
        view = self._service.channel_view(channel)
        if not view["on"]:
            return
        end = self._merged_end(slots, zone, now, following)
        minutes = self._run_for(channel, view, end, now)
        # A heater near its max ON cannot reach the slot: let the slot start it after its rest.
        if minutes is None or now + timedelta(minutes=minutes) < following.start:
            return
        try:
            await self._service.switch(channel.id, True, minutes, f"rule:schedule-{schedule_id}")
        except LimitError:
            self._schedule_retry_at[schedule_id] = now + JOIN_REFUSED_WAIT
        except DriverError:
            self._schedule_retry_at[schedule_id] = now + RETRY

    @staticmethod
    def _merged_end(
        slots: list[timetable.Slot], zone: ZoneInfo, now: datetime, window: timetable.Window
    ) -> datetime:
        end = window.end
        for following in timetable.windows(slots, zone, now):
            if following.start == end:  # touching slots: one timer, no OFF and ON in between
                end = following.end
        return end

    @staticmethod
    def _run_for(
        channel: Channel, view: dict[str, Any], end: datetime, now: datetime
    ) -> int | None:
        """Minutes of ON that reach `end`, kept within the channel's max ON. None: nothing to do."""
        minutes = floor((end - now).total_seconds() / 60)
        left = view["seconds_left"] if view["on"] else 0
        if left and now + timedelta(seconds=left) >= end - timedelta(minutes=1):
            return None  # its timer already gets there
        limit = max_unsafe_minutes(channel)
        if view["on"] and limit is not None:
            already = (view["state_seconds"] or 0) / 60
            minutes = min(minutes, floor(limit - already))
            if minutes * 60 <= left:
                return None  # the max ON is reached before the timer ends anyway
        return minutes if minutes >= 1 else None

    def _update_schedule(self, schedule_id: int, handled: datetime, error: str | None) -> None:
        with Session(self._db) as db:
            schedule = db.get(Schedule, schedule_id)
            if schedule is None or not schedule.enabled:
                return  # stopped while the command was on its way
            schedule.handled_start, schedule.error = handled, error
            db.commit()

    async def _advance(self, run_id: int) -> None:
        now = self._service.now()
        with Session(self._db, expire_on_commit=False) as db:
            run = db.get(RuleRun, run_id)
            rule = db.get(Rule, run.rule_id)
            channel = db.get(Channel, rule.channel_id)
            steps = plan.parse(rule.params)
            if now >= run.step_ends_at + SETTLE:
                current = plan.Position(run.step, run.round, run.step_ends_at)
                position = plan.advance(steps, rule.params["repeat"], current, now)
                if position is None:
                    run.status, run.ended_at, rule.enabled = "done", now, False
                    db.commit()
                    return
                run.step, run.round, run.step_ends_at = (
                    position.step, position.round, position.ends_at,
                )
                run.applied = False
                db.commit()
        if not run.applied and now >= self._retry_at.get(rule.id, now):
            await self._apply(rule, run, channel, steps[run.step], now)

    async def _apply(
        self, rule: Rule, run: RuleRun, channel: Channel, step: plan.Step, now: datetime
    ) -> None:
        status = await self._service.refresh(channel.device_id)
        if not status.online:
            self._retry_at[rule.id] = now + RETRY  # the plan keeps moving with the clock
            return
        state = self._service.channel_view(channel)
        planned = timedelta(minutes=step.minutes)
        if step.on and state["rest_seconds"]:
            # Look again when the rest is over (not every tick), still with the full step ahead.
            wait = timedelta(seconds=min(state["rest_seconds"], RETRY.total_seconds()))
            self._update(run.id, step_ends_at=now + wait + planned)
            self._retry_at[rule.id] = now + wait
            return
        minutes = max(1, ceil((run.step_ends_at - now).total_seconds() / 60))
        # Leaving the safe state, and any plain ON, is ended by the timer inside the device.
        safe = safe_state(channel)
        timed = step.on if safe is None else step.on != safe
        done = state["on"] == step.on and not state["seconds_left"]
        try:
            if timed or not done:
                await self._service.switch(
                    channel.id, step.on, minutes if timed else None, f"rule:{rule.id}"
                )
        except LimitError as exc:
            self._update(run.id, status="paused", error=str(exc))
            return
        except DriverError:
            self._retry_at[rule.id] = now + RETRY
            return
        self._update(run.id, applied=True, step_ends_at=now + timedelta(minutes=minutes))

    def _update(self, run_id: int, **values: Any) -> None:
        with Session(self._db) as db:
            run = db.get(RuleRun, run_id)
            if run.status != "running":
                return  # stopped or paused while the command was on its way
            for key, value in values.items():
                setattr(run, key, value)
            db.commit()

    def _end_runs(self, db: Session, rule: Rule) -> None:
        runs = db.exec(
            select(RuleRun).where(RuleRun.rule_id == rule.id, col(RuleRun.ended_at).is_(None))
        )
        for run in runs:
            run.status, run.ended_at = "stopped", self._service.now()

    @staticmethod
    def _schedule(db: Session, channel_id: int) -> Schedule | None:
        return db.exec(select(Schedule).where(Schedule.channel_id == channel_id)).first()

    @staticmethod
    def _zone(db: Session, channel_id: int) -> ZoneInfo:
        channel = db.get(Channel, channel_id)
        device = db.get(Device, channel.device_id) if channel else None
        site = db.get(Site, device.site_id) if device else None
        return ZoneInfo(site.timezone if site else "Asia/Kolkata")

    @staticmethod
    def _rule(db: Session, channel_id: int) -> Rule | None:
        return db.exec(select(Rule).where(Rule.channel_id == channel_id)).first()

    @staticmethod
    def _run(db: Session, rule_id: int) -> RuleRun | None:
        """The newest run. Finished and stopped runs only tell the last status."""
        return db.exec(
            select(RuleRun).where(RuleRun.rule_id == rule_id).order_by(col(RuleRun.id).desc())
        ).first()
