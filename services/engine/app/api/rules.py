"""ON/OFF cycles. There is no delete: a cycle can be stopped or replaced."""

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
