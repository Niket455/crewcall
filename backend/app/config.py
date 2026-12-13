"""App settings, loaded from environment variables (and a local .env file in dev)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_env: str = "dev"
    database_url: str = "postgresql://crewcall:crewcall@localhost:5432/crewcall"


@lru_cache
def get_settings() -> Settings:
    return Settings()
