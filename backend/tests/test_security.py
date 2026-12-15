"""Unit tests for app.security. No database needed."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import DEV_INTERNAL_SECRET, DEV_JWT_SECRET, Settings, get_settings
from app.security import (
    JWT_ALGORITHM,
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)


def test_password_hash_is_argon2id_and_verifies() -> None:
    hashed = hash_password("correct horse battery")
    assert hashed.startswith("$argon2id$")
    assert "correct horse battery" not in hashed
    assert verify_password("correct horse battery", hashed)
    assert not verify_password("wrong password", hashed)


def test_same_password_hashes_differently() -> None:
    assert hash_password("same-password") != hash_password("same-password")  # random salt


def test_verify_against_missing_user_is_false() -> None:
    assert verify_password("anything", None) is False


def test_access_token_round_trip() -> None:
    user_id = uuid.uuid4()
    assert decode_access_token(create_access_token(user_id)) == user_id


def test_expired_access_token_is_rejected() -> None:
    long_ago = datetime.now(UTC) - timedelta(hours=1)
    with pytest.raises(InvalidTokenError):
        decode_access_token(create_access_token(uuid.uuid4(), now=long_ago))


def test_token_signed_with_other_secret_is_rejected() -> None:
    forged = jwt.encode(
        {"sub": str(uuid.uuid4()), "type": "access", "iat": 0, "exp": 9999999999},
        "attacker-secret-that-is-long-enough-for-hs256",
        algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(forged)


def test_unsigned_alg_none_token_is_rejected() -> None:
    forged = jwt.encode(
        {"sub": str(uuid.uuid4()), "type": "access", "iat": 0, "exp": 9999999999},
        None,
        algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(forged)


def test_non_access_token_type_is_rejected() -> None:
    token = jwt.encode(
        {"sub": str(uuid.uuid4()), "type": "refresh", "iat": 0, "exp": 9999999999},
        get_settings().jwt_secret,
        algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(token)


def test_refresh_tokens_are_random_and_hash_stably() -> None:
    a, b = new_refresh_token(), new_refresh_token()
    assert a != b and len(a) >= 43  # 32 bytes, base64url
    assert hash_refresh_token(a) == hash_refresh_token(a)
    assert len(hash_refresh_token(a)) == 64


def test_production_refuses_the_dev_secret() -> None:
    real = "x" * 40
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(app_env="prod", jwt_secret=DEV_JWT_SECRET, internal_secret=real)
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(app_env="prod", jwt_secret="", internal_secret=real)  # empty means unset
    with pytest.raises(ValueError, match="INTERNAL_SECRET"):
        Settings(app_env="prod", jwt_secret=real, internal_secret=DEV_INTERNAL_SECRET)
    with pytest.raises(ValueError, match="INTERNAL_SECRET"):
        Settings(app_env="prod", jwt_secret=real, internal_secret="too-short")
    url = "postgresql://u:p@db.example.com:5432/postgres"
    secrets = {"jwt_secret": real, "internal_secret": "y" * 40}
    with pytest.raises(ValueError, match="WEB_PROXY_SECRET"):
        Settings(app_env="prod", **secrets, database_url=url)
    Settings(app_env="prod", **secrets, web_proxy_secret="z" * 40, database_url=url)  # fine


def test_empty_secret_in_dev_falls_back_to_dev_secret() -> None:
    settings = Settings(app_env="dev", jwt_secret="", internal_secret="")
    assert settings.jwt_secret == DEV_JWT_SECRET
    assert settings.internal_secret == DEV_INTERNAL_SECRET
