"""Typed environment configuration."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded only from environment variables or `.env`."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "School Leave Management System"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./data/slms.db"
    jwt_secret_key: SecretStr = Field(default=SecretStr("change-this-before-production"))
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=480, ge=1, le=10_080)
    whatsapp_bridge_url: str | None = None
    whatsapp_webhook_token: SecretStr | None = None

    @model_validator(mode="after")
    def production_secret_must_not_use_example_value(self) -> "Settings":
        """Prevent the documented development secret from reaching production."""
        if (
            self.app_env == "production"
            and self.jwt_secret_key.get_secret_value() == "change-this-before-production"
        ):
            raise ValueError("JWT_SECRET_KEY must be changed in production")
        return self

    @field_validator("log_level")
    @classmethod
    def normalise_log_level(cls, value: str) -> str:
        value = value.upper()
        valid_levels = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if value not in valid_levels:
            msg = f"LOG_LEVEL must be one of: {', '.join(sorted(valid_levels))}"
            raise ValueError(msg)
        return value


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings object for dependency injection."""
    return Settings()
