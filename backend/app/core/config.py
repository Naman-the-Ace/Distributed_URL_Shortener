"""Application configuration loaded from environment variables / .env."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Application
    APP_NAME: str = "URL Shortener"
    APP_DEBUG: bool = False
    APP_INSTANCE_ID: str = "api-local"
    BASE_URL: str = "http://localhost:8000"
    SESSION_COOKIE_SECURE: bool = False
    SESSION_TTL_HOURS: int = Field(default=168, gt=0)

    # PostgreSQL
    DATABASE_URL: str

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalize_postgres_scheme(cls, value: str) -> str:
        # Managed providers (Render, Railway, Heroku, Supabase, ...) commonly
        # hand out connection strings as postgres:// or a bare postgresql://,
        # neither of which SQLAlchemy 2.0 accepts (it requires the driver in
        # the scheme). Rewriting here means the exact string a provider
        # copies into DATABASE_URL just works, instead of needing manual
        # editing on every deploy / credential rotation.
        if value.startswith("postgres://"):
            return "postgresql+psycopg2://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg2://" + value[len("postgresql://") :]
        return value

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    URL_CACHE_TTL_SECONDS: int = Field(default=3600, gt=0)

    # Validation
    SHORT_CODE_LENGTH: int = 7
    MAX_URL_LENGTH: int = 2048

    # Analytics
    ANALYTICS_MAX_RECENT_ACCESSES: int = Field(default=100, gt=0)
    ANALYTICS_STREAM: str = "analytics:clicks"
    ANALYTICS_CONSUMER_GROUP: str = "analytics-workers"
    ANALYTICS_DEAD_LETTER_STREAM: str = "analytics:clicks:dlq"
    ANALYTICS_MAX_DELIVERIES: int = Field(default=5, gt=0)

    # Security / CORS
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    # Rate limiting (token bucket)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_BUCKET_CAPACITY: int = Field(default=20, gt=0)
    RATE_LIMIT_REFILL_TOKENS: int = Field(default=20, gt=0)
    RATE_LIMIT_REFILL_INTERVAL_SECONDS: int = Field(default=60, gt=0)

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    # DATABASE_URL has no default because it's genuinely required, but
    # pydantic-settings populates it from the environment/.env at runtime,
    # not from a constructor kwarg here - mypy has no way to know that.
    return Settings()  # type: ignore[call-arg]
