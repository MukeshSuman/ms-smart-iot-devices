"""Shared route dependencies."""

import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.config import get_settings
from app.service import ControlService


def require_token(request: Request) -> None:
    token = get_settings().api_token.get_secret_value()
    # An empty token is only possible with the simulator (see Settings).
    sent = request.headers.get("authorization", "")
    if token and not secrets.compare_digest(sent.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Missing or wrong API token")


def get_service(request: Request) -> ControlService:
    return request.app.state.service


Service = Annotated[ControlService, Depends(get_service)]
