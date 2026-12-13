"""App settings, loaded from environment variables (and a local .env file in dev)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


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

    app_env: str = "dev"
    database_url: str = "postgresql://crewcall:crewcall@localhost:5432/crewcall"
    test_database_url: str = "postgresql://crewcall:crewcall@localhost:5432/crewcall_test"

    @property
    def sqlalchemy_url(self) -> str:
        return to_sqlalchemy_url(self.database_url)


@lru_cache
def get_settings() -> Settings:
    return Settings()
