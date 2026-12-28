"""Tuya cloud login, so a switch away from the home Wi-Fi can still be controlled.

The secret goes in and never comes back out: replies only say whether a login is saved.
"""

import asyncio
from typing import Any

import tinytuya
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr

from app.api.deps import require_token
from app.cloud import MONTHLY_FREE_CALLS, CloudLogin

router = APIRouter(dependencies=[Depends(require_token)])


class CloudIn(BaseModel):
    access_id: str = Field(min_length=1, max_length=100)
    access_secret: SecretStr = Field(min_length=1, max_length=100)


@router.get("/cloud")
async def cloud_status(request: Request) -> dict[str, Any]:
    store = request.app.state.cloud
    return {
        "configured": store is not None and store.get() is not None,
        "available": store is not None,  # not in simulator mode
        "calls_this_month": store.calls_this_month() if store else 0,
        "monthly_free_calls": MONTHLY_FREE_CALLS,
    }


@router.post("/cloud")
async def save_cloud(body: CloudIn, request: Request) -> dict[str, Any]:
    store = request.app.state.cloud
    if store is None:
        raise HTTPException(409, "Simulator mode mein Tuya cloud ki zaroorat nahi.")
    login = CloudLogin(body.access_id.strip(), body.access_secret.get_secret_value().strip())
    if not await asyncio.to_thread(_works, login):
        raise HTTPException(
            409,
            "Tuya login nahi hua. Access ID aur Access Secret dobara copy karo "
            "(data centre: India).",
        )
    store.count_call()
    store.save(login)
    request.app.state.cloud_driver.reset()
    return await cloud_status(request)


def _works(login: CloudLogin) -> bool:
    try:
        cloud = tinytuya.Cloud(
            apiRegion=login.region, apiKey=login.access_id, apiSecret=login.secret
        )
    except Exception:  # network errors of many types; never echo the secret
        return False
    return not cloud.error
