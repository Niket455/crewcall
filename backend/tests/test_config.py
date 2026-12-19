"""Production settings: a wrong value must stop the deploy, not half-work."""

import pytest

from app.config import DEV_DATABASE_URL, Settings

POOLER = "postgresql://postgres.ref:pw@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres"


def prod(database_url: str) -> Settings:
    return Settings(
        app_env="prod",
        jwt_secret="x" * 40,
        internal_secret="y" * 40,
        web_proxy_secret="z" * 40,
        database_url=database_url,
    )


def test_production_needs_its_own_database() -> None:
    with pytest.raises(ValueError, match="Set DATABASE_URL"):
        prod(DEV_DATABASE_URL)


def test_production_refuses_the_transaction_mode_port() -> None:
    with pytest.raises(ValueError, match="port 5432"):
        prod(POOLER.replace(":5432/", ":6543/"))


def test_an_at_sign_in_the_password_is_refused_without_showing_it() -> None:
    with pytest.raises(ValueError, match="exactly one @") as error:
        prod(POOLER.replace(":pw@", ":my@secret@"))
    assert "secret@" not in str(error.value)


def test_production_requires_encryption_to_the_database() -> None:
    settings = prod(POOLER)
    assert settings.sqlalchemy_url.endswith("/postgres?sslmode=require")
    assert settings.psycopg_dsn.endswith("/postgres?sslmode=require")  # the listener too
    assert prod(f"{POOLER}?x=1").database_url.endswith("?x=1&sslmode=require")


def test_an_explicit_sslmode_is_kept() -> None:
    url = f"{POOLER}?sslmode=verify-full"
    assert prod(url).database_url == url


def test_dev_database_url_is_left_alone() -> None:
    assert Settings(app_env="dev", database_url=DEV_DATABASE_URL).database_url == DEV_DATABASE_URL


def test_a_settings_error_never_shows_the_settings() -> None:
    """It ends up in the host's build log."""
    with pytest.raises(ValueError) as error:
        prod(DEV_DATABASE_URL)
    assert "input_value" not in str(error.value)
    assert "yyyy" not in str(error.value)


def test_gemini_needs_its_key() -> None:
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        Settings(app_env="dev", ai_provider="gemini", gemini_api_key=" ")
    assert Settings(app_env="dev", ai_provider="gemini", gemini_api_key="k").ai_provider == "gemini"


def test_production_refuses_the_fake_model() -> None:
    with pytest.raises(ValueError, match="AI_PROVIDER=fake"):
        Settings(**prod(POOLER).model_dump() | {"ai_provider": "fake"})
    assert Settings(app_env="dev", ai_provider="fake").ai_provider == "fake"


def test_ai_is_off_unless_switched_on() -> None:
    assert Settings(app_env="dev").ai_provider == "off"


def test_logs_are_json_in_production_and_text_elsewhere() -> None:
    assert prod(POOLER).log_format == "json"
    assert Settings(app_env="dev").log_format == "text"
    assert Settings(app_env="dev", log_format="json").log_format == "json"


def test_production_refuses_text_logs() -> None:
    # Text lines keep full tracebacks, whose error messages can quote personal data.
    with pytest.raises(ValueError, match="LOG_FORMAT=text"):
        Settings(**prod(POOLER).model_dump() | {"log_format": "text"})
