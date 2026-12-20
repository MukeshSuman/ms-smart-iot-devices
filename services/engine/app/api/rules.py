"""ON/OFF cycles and daily schedules. There is no delete: they can be stopped or replaced."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import require_token

router = APIRouter(dependencies=[Depends(require_token)])


class RuleIn(BaseModel):
    channel_id: int
    type: Literal["sequence"] = "sequence"
    steps: list[dict[Literal["on", "off"], int]] = Field(min_length=2)
    repeat: int | None = Field(default=None, ge=1, le=1000)


class SlotIn(BaseModel):
    start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    days: list[int] = Field(default=[0, 1, 2, 3, 4, 5, 6], min_length=1, max_length=7)


class RangeIn(BaseModel):
    """A planned stretch of the day; a guide for the dashboard only."""

    start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    enabled: bool = True


class ScheduleIn(BaseModel):
    channel_id: int
    slots: list[SlotIn] = Field(min_length=1, max_length=12)
    ranges: list[RangeIn] = Field(default=[], max_length=2)


@router.get("/channels/{channel_id}/schedule")
async def get_schedule(channel_id: int, request: Request) -> dict[str, Any] | None:
    return request.app.state.scheduler.view_schedule(channel_id)


@router.post("/schedules")
async def save_schedule(body: ScheduleIn, request: Request) -> dict[str, int]:
    slots = [slot.model_dump() for slot in body.slots]
    ranges = [r.model_dump() for r in body.ranges]
    schedule = request.app.state.scheduler.save_schedule(body.channel_id, slots, ranges)
    return {"id": schedule.id}


@router.post("/schedules/{schedule_id}/enable", status_code=204)
async def enable_schedule(schedule_id: int, request: Request) -> None:
    request.app.state.scheduler.start_schedule(schedule_id)
    await request.app.state.scheduler.tick()  # a slot running now starts at once


@router.post("/schedules/{schedule_id}/disable", status_code=204)
async def disable_schedule(schedule_id: int, request: Request) -> None:
    request.app.state.scheduler.stop_schedule(schedule_id)


@router.get("/channels/{channel_id}/rule")
async def get_rule(channel_id: int, request: Request) -> dict[str, Any] | None:
    return request.app.state.scheduler.view(channel_id)


@router.post("/rules")
async def save_rule(body: RuleIn, request: Request) -> dict[str, int]:
    rule = request.app.state.scheduler.save(body.channel_id, body.steps, body.repeat)
    return {"id": rule.id}


@router.post("/rules/{rule_id}/enable", status_code=204)
async def enable_rule(rule_id: int, request: Request) -> None:
    request.app.state.scheduler.start(rule_id)
    await request.app.state.scheduler.tick()  # act now instead of at the next tick


@router.post("/rules/{rule_id}/disable", status_code=204)
async def disable_rule(rule_id: int, request: Request) -> None:
    request.app.state.scheduler.stop(rule_id)
