"""Environment settings. Secrets come from env vars only and are never logged."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_TOKENS = {"", "change-me", "change-me-too"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "live": always the real devices (the NAS). "local": a development machine, which starts
    # with the simulator every time and can be switched to the real devices from the dashboard.
    # Unset: taken from DRIVER, so older setups keep working.
    app_env: str = ""
    driver: Literal["sim", "tuya"] = "sim"
    data_dir: Path = Path("data")
    poll_seconds: int = Field(default=30, ge=5, le=60)
    api_token: SecretStr = SecretStr("")
    mcp_token: SecretStr = SecretStr("")
    # Home network to search for new devices. The container cannot detect it by itself.
    lan_subnet: str = ""
    # Comma-separated Tuya ids of devices whose channel 1 is the heavy-load output.
    heavy_load_device_ids: str = "sim-2"

    @property
    def environment(self) -> Literal["local", "live"]:
        if self.app_env in ("local", "live"):
            return self.app_env  # type: ignore[return-value]
        return "live" if self.driver == "tuya" else "local"

    @property
    def real_token(self) -> bool:
        return self.api_token.get_secret_value() not in PLACEHOLDER_TOKENS

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.app_env not in ("", "local", "live"):
            raise ValueError("APP_ENV must be local or live")
        if self.environment == "live" and not self.real_token:
            raise ValueError("APP_ENV=live needs a real API_TOKEN (openssl rand -hex 32)")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
