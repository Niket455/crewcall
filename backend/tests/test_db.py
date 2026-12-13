import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import to_sqlalchemy_url


@pytest.mark.parametrize(
    "raw",
    [
        "postgresql://u:p@h:5432/db",
        "postgres://u:p@h:5432/db",  # Some hosts (older Heroku/Render) use this scheme
        "postgresql+psycopg://u:p@h:5432/db",
    ],
)
def test_to_sqlalchemy_url_uses_psycopg(raw: str) -> None:
    assert to_sqlalchemy_url(raw) == "postgresql+psycopg://u:p@h:5432/db"


def test_to_sqlalchemy_url_rejects_other_databases() -> None:
    with pytest.raises(ValueError):
        to_sqlalchemy_url("sqlite:///x.db")


async def test_session_talks_to_postgres(db_session: AsyncSession) -> None:
    version = (await db_session.execute(text("SHOW server_version"))).scalar_one()
    assert version.startswith("17")


def test_migrations_downgrade_and_upgrade_cleanly(alembic_config: Config) -> None:
    # Catches broken downgrade() functions before they matter in production.
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
