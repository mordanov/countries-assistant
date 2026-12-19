"""The only module that reads environment variables (D-06)."""

from enum import StrEnum
from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_MARKERS = ("change", "secret", "password", "example", "todo")


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"
    secret_key: SecretStr  # no default: a missing value stops startup
    cors_origins: list[str] = []  # JSON list; explicit origins only (D-46)
    database_url: SecretStr
    planner_api_key: SecretStr  # X-API-Key of the weekly planner (POST /api/v1/lessons/next)

    # Telegram bot. The API does not need them; the bot refuses to start without them.
    telegram_bot_token: SecretStr | None = None
    telegram_allowed_user_id: int | None = None

    # Archive Bundle API. Turn it off only for local development.
    archive_enabled: bool = True
    archive_bundle_api_url: str = "http://archive-backend:8000"
    archive_bundle_api_key: SecretStr | None = None

    # Hetzner Object Storage (S3-compatible, private bucket).
    s3_endpoint_url: str
    s3_region: str
    s3_bucket: str
    s3_access_key_id: SecretStr
    s3_secret_access_key: SecretStr

    @model_validator(mode="after")
    def _require_archive_key(self) -> "Settings":
        if self.archive_enabled and not self.archive_bundle_api_key:
            raise ValueError("ARCHIVE_BUNDLE_API_KEY is required unless ARCHIVE_ENABLED=false")
        return self

    @model_validator(mode="after")
    def _refuse_weak_secret_in_production(self) -> "Settings":
        if self.environment is Environment.PRODUCTION:
            value = self.secret_key.get_secret_value()
            if len(value) < 32 or any(m in value.lower() for m in _WEAK_MARKERS):
                raise ValueError("SECRET_KEY is too weak for production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
