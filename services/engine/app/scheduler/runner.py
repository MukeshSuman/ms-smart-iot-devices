"""Runs ON/OFF cycles.

Every command goes through ControlService, so limits and device timers always apply. An ON
step is switched OFF by the timer inside the device. Only the next ON needs this engine.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from math import ceil
from typing import Any

from sqlmodel import Session, col, select

from app import heartbeat
from app.db.models import Channel, Rule, RuleRun
from app.drivers.base import DriverError
from app.safety.policy import LimitError, safe_state
from app.scheduler import plan
from app.service import ControlService, NotFoundError

log = logging.getLogger(__name__)
TICK_S = 2
# The device timer ends at the same moment as the step. Sending a command right then could
# cross with its toggle, so let the device finish first. Real ones can be some seconds late.
SETTLE = timedelta(seconds=10)
RETRY = timedelta(seconds=15)


class Scheduler:
    def __init__(self, service: ControlService) -> None:
        self._service = service
        self._db = service.db
        self._retry_at: dict[int, datetime] = {}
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

    def pause_channel(self, channel_id: int) -> None:
        """Someone switched by hand: their wish wins until the cycle is started again."""
        with Session(self._db) as db:
            rule = self._rule(db, channel_id)
            run = self._run(db, rule.id) if rule else None
            if run and run.status == "running":
                run.status = "paused"
                db.commit()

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
            self._update(run.id, step_ends_at=now + planned)  # start after the rest, full length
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
    def _rule(db: Session, channel_id: int) -> Rule | None:
        return db.exec(select(Rule).where(Rule.channel_id == channel_id)).first()

    @staticmethod
    def _run(db: Session, rule_id: int) -> RuleRun | None:
        """The newest run. Finished and stopped runs only tell the last status."""
        return db.exec(
            select(RuleRun).where(RuleRun.rule_id == rule_id).order_by(col(RuleRun.id).desc())
        ).first()
