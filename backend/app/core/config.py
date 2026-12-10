"""Application configuration and timezone utilities for QuoteDaily."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized backend configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "QuoteDaily"
    app_env: str = "development"
    app_timezone: str = "Asia/Kolkata"
    debug: bool = False

    # PostgreSQL in production; SQLite fallback only if explicitly configured for local testing
    database_url: str = "sqlite:///./quotedaily_dev.db"

    # Google Gemini API (Backend ONLY)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_timeout_seconds: int = 30
    gemini_max_retries: int = 3

    # JWT & Crypto
    jwt_secret_key: str = Field(
        default="dev-only-change-this-secret-key-before-deploying-to-render-production"
    )
    jwt_algorithm: str = "HS256"
    user_token_expire_minutes: int = 43200  # 30 days
    admin_token_expire_minutes: int = 720  # 12 hours

    # Admin Bootstrap
    admin_email: str = "admin@quotedaily.app"
    admin_password_hash: str = ""
    admin_default_name: str = "QuoteDaily Admin"

    # CORS
    cors_origins: str = "*"

    # Quota rules
    daily_free_quota: int = 5
    daily_quotes_count: int = 5

    # Brevo Transactional Email API (Backend ONLY)
    brevo_api_key: str = ""
    brevo_sender_email: str = ""
    brevo_sender_name: str = "QuoteDaily"
    brevo_api_url: str = "https://api.brevo.com/v3/smtp/email"
    brevo_timeout_seconds: int = 15

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.app_timezone)

    @property
    def cors_origin_list(self) -> list[str]:
        raw = (self.cors_origins or "*").strip()
        if raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def now_ist(settings: Settings | None = None) -> datetime:
    """Return current timezone-aware datetime in APP_TIMEZONE (Asia/Kolkata)."""
    cfg = settings or get_settings()
    return datetime.now(cfg.tz)


def today_ist(settings: Settings | None = None) -> date:
    """Return current calendar date in APP_TIMEZONE (Asia/Kolkata)."""
    return now_ist(settings).date()


def next_midnight_ist(settings: Settings | None = None) -> datetime:
    """Return the next 12:00 AM IST boundary."""
    cfg = settings or get_settings()
    current = now_ist(cfg)
    tomorrow = current.date() + timedelta(days=1)
    return datetime.combine(tomorrow, time.min, tzinfo=cfg.tz)
