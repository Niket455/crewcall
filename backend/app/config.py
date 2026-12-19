"""App settings, loaded from environment variables (and a local .env file in dev)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Only good enough for a laptop. Production refuses to start with it (see below).
DEV_JWT_SECRET = "dev-only-insecure-secret-change-me-0123456789"
DEV_INTERNAL_SECRET = "dev-only-internal-secret-change-me-0123456789"
DEV_WEB_PROXY_SECRET = "dev-only-web-proxy-secret-change-me-0123456789"
DEV_DATABASE_URL = "postgresql://crewcall:crewcall@localhost:5432/crewcall"


def to_sqlalchemy_url(url: str) -> str:
    """Turn a plain Postgres URL (as Supabase and Docker give it) into one that names our driver.

    SQLAlchemy needs `postgresql+psycopg://` to pick psycopg 3. The same URL works for the async
    engine (app) and the sync engine (Alembic), because psycopg 3 supports both.
    """
    for prefix in ("postgresql+psycopg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    raise ValueError("DATABASE_URL must start with postgresql:// or postgres://")


class Settings(BaseSettings):
    # hide_input_in_errors: otherwise a wrong setting prints part of all of them, secrets included,
    # into the host's build log.
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), extra="ignore", hide_input_in_errors=True
    )

    app_env: str = "dev"  # dev | test | prod
    database_url: str = DEV_DATABASE_URL
    test_database_url: str = "postgresql://crewcall:crewcall@localhost:5432/crewcall_test"

    # Most database connections requests may use at once; the live-updates listener adds one more.
    # Supabase's free session pooler gives 15 in total, and during a deploy the old and the new
    # server run side by side while migrations use one: 2 x (5 + 1) + 1 = 13.
    db_pool_size: int = Field(default=5, ge=1)

    # Auth
    jwt_secret: str = DEV_JWT_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    # Shared secret for /internal/* (pg_cron sends it in the X-Internal-Secret header).
    internal_secret: str = DEV_INTERNAL_SECRET

    # Shared with the website's server (same name there). Only a request that carries it may say
    # which visitor it is for; see Visitor in app/api/deps.py.
    web_proxy_secret: str = DEV_WEB_PROXY_SECRET

    # Password for the dev/demo seed accounts (scripts/seed_dev.py). Never used by the app.
    seed_password: str = ""

    # AI (docs/ai.md). "off": AI requests are refused and no worker runs. "fake": canned answers,
    # for dev without a key (prod refuses it). "gemini": the real model, which needs the key.
    ai_provider: Literal["off", "fake", "gemini"] = "off"
    gemini_api_key: str = ""
    ai_model: str = "gemini-3.8-flash"
    # Google's free quota is per project and small; its real numbers are in AI Studio. Keep ours a
    # little below them, so that we stop before Google does.
    ai_rpm: int = Field(default=5, ge=1)  # model calls per minute, whole app
    ai_daily_limit: int = Field(default=200, ge=0)  # calls per day (from midnight Pacific time)
    ai_demo_daily_limit: int = Field(default=30, ge=0)  # of those, all demo visitors together
    ai_user_hourly_limit: int = Field(default=10, ge=1)  # AI requests per person per hour
    ai_concurrency: int = Field(default=1, ge=1)  # jobs the worker runs at once

    # Log lines (app/logs.py): "json" for a log tool, "text" for a terminal. Unset = json in
    # production, text elsewhere. Production refuses text: its tracebacks include error messages,
    # which can quote personal data.
    log_format: Literal["text", "json"] | None = None

    # Error reports (app/error_reports.py). Empty = off, as in tests and CI. A DSN only lets
    # someone send events to the project, but it still stays out of git.
    sentry_dsn: str = ""

    @model_validator(mode="after")
    def _refuse_dev_settings_outside_dev(self) -> "Settings":
        # "JWT_SECRET=" in .env means "not set", never "empty key".
        if not self.jwt_secret.strip():
            self.jwt_secret = DEV_JWT_SECRET
        if not self.internal_secret.strip():
            self.internal_secret = DEV_INTERNAL_SECRET
        if not self.web_proxy_secret.strip():
            self.web_proxy_secret = DEV_WEB_PROXY_SECRET
        if self.ai_provider == "gemini" and not self.gemini_api_key.strip():
            raise ValueError("Set GEMINI_API_KEY, or AI_PROVIDER=off.")
        if self.log_format is None:
            self.log_format = "text" if self.app_env in ("dev", "test") else "json"
        if self.app_env in ("dev", "test"):
            return self
        if self.log_format == "text":
            raise ValueError("LOG_FORMAT=text is for development; use json (or leave it unset).")
        if self.ai_provider == "fake":
            raise ValueError("AI_PROVIDER=fake gives made-up answers; use gemini or off.")
        for name, value, dev_value in (
            ("JWT_SECRET", self.jwt_secret, DEV_JWT_SECRET),
            ("INTERNAL_SECRET", self.internal_secret, DEV_INTERNAL_SECRET),
            ("WEB_PROXY_SECRET", self.web_proxy_secret, DEV_WEB_PROXY_SECRET),
        ):
            if value == dev_value or len(value) < 32:
                raise ValueError(f"Set {name} to a random string of 32+ characters in production.")
        if self.database_url == DEV_DATABASE_URL:
            raise ValueError("Set DATABASE_URL to the production database.")
        if self.database_url.count("@") != 1:
            # An "@" in the password ends it too early: the rest is taken for the host name, and
            # the connection error then prints it.
            raise ValueError(
                "DATABASE_URL must contain exactly one @. Use a password of letters and digits."
            )
        if ":6543/" in self.database_url:
            # Everything would seem to work, except that LISTEN hears nothing.
            raise ValueError("DATABASE_URL must use port 5432 (session mode), not 6543.")
        if "sslmode=" not in self.database_url:
            # The driver's default ("prefer") silently falls back to an unencrypted connection.
            separator = "&" if "?" in self.database_url else "?"
            self.database_url += f"{separator}sslmode=require"
        return self

    @property
    def sqlalchemy_url(self) -> str:
        return to_sqlalchemy_url(self.database_url)

    @property
    def psycopg_dsn(self) -> str:
        """The same database for a plain psycopg connection (the live-updates listener)."""
        return self.sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
