"""App settings, loaded from environment variables (and a local .env file in dev)."""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Only good enough for a laptop. Production refuses to start with it (see below).
DEV_JWT_SECRET = "dev-only-insecure-secret-change-me-0123456789"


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
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_env: str = "dev"  # dev | test | prod
    database_url: str = "postgresql://crewcall:crewcall@localhost:5432/crewcall"
    test_database_url: str = "postgresql://crewcall:crewcall@localhost:5432/crewcall_test"

    # Auth
    jwt_secret: str = DEV_JWT_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    @model_validator(mode="after")
    def _require_real_secret_outside_dev(self) -> "Settings":
        if not self.jwt_secret.strip():  # "JWT_SECRET=" in .env means "not set", never "empty key"
            self.jwt_secret = DEV_JWT_SECRET
        if self.app_env not in ("dev", "test") and (
            self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32
        ):
            raise ValueError("Set JWT_SECRET to a random string of 32+ characters in production.")
        return self

    @property
    def sqlalchemy_url(self) -> str:
        return to_sqlalchemy_url(self.database_url)


@lru_cache
def get_settings() -> Settings:
    return Settings()
