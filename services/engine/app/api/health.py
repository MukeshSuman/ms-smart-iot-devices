from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import get_settings

router = APIRouter()


class Health(BaseModel):
    status: Literal["ok"]
    driver: str
    simulator: bool


@router.get("/health")
async def health() -> Health:
    driver = get_settings().driver
    return Health(status="ok", driver=driver, simulator=driver == "sim")
