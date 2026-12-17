"""Environment settings. Secrets come from env vars only and are never logged."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_TOKENS = {"", "change-me", "change-me-too"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    driver: Literal["sim", "tuya"] = "sim"
    data_dir: Path = Path("data")
    poll_seconds: int = Field(default=30, ge=5, le=60)
    api_token: SecretStr = SecretStr("")
    mcp_token: SecretStr = SecretStr("")
    # Home network to search for new devices. The container cannot detect it by itself.
    lan_subnet: str = ""
    # Comma-separated Tuya ids of devices whose channel 1 is the heavy-load output.
    heavy_load_device_ids: str = "sim-2"

    @model_validator(mode="after")
    def real_device_needs_a_real_token(self) -> Self:
        if self.driver == "tuya" and self.api_token.get_secret_value() in PLACEHOLDER_TOKENS:
            raise ValueError("DRIVER=tuya needs a real API_TOKEN in .env (openssl rand -hex 32)")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
