"""Passwords, access tokens (JWT) and refresh tokens. Pure functions: no database here."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.config import get_settings

JWT_ALGORITHM = "HS256"

# Argon2id with pwdlib's recommended parameters (OWASP's current first choice).
_password_hash = PasswordHash.recommended()

# Verified against when the email doesn't exist, so "unknown email" takes as long as
# "wrong password" and response timing can't be used to discover which emails have accounts.
_DUMMY_HASH = _password_hash.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        _password_hash.verify(password, _DUMMY_HASH)
        return False
    return _password_hash.verify(password, password_hash)


class InvalidTokenError(Exception):
    """Access token is missing, malformed, expired, or not an access token."""


def create_access_token(user_id: uuid.UUID, now: datetime | None = None) -> str:
    settings = get_settings()
    now = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "type": "access",  # so a different kind of token we add later can't be used as one
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=JWT_ALGORITHM)


@dataclass(frozen=True)
class AccessToken:
    user_id: uuid.UUID
    expires_at: datetime


def read_access_token(token: str) -> AccessToken:
    """Return what a valid access token says, or raise InvalidTokenError."""
    try:
        # algorithms is pinned: never trust the token's own header to pick it ("alg: none" attack)
        claims = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
        if claims.get("type") != "access":
            raise InvalidTokenError("not an access token")
        return AccessToken(
            user_id=uuid.UUID(claims["sub"]),
            expires_at=datetime.fromtimestamp(claims["exp"], UTC),
        )
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidTokenError(str(exc)) from exc


def decode_access_token(token: str) -> uuid.UUID:
    """Return the user id inside a valid access token, or raise InvalidTokenError."""
    return read_access_token(token).user_id


def new_refresh_token() -> str:
    """256 random bits, URL-safe. Shown to the client once; only its hash is stored."""
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    # Plain SHA-256 is right here (unlike passwords): the token is 256 random bits, so there is
    # nothing to brute-force, and a fast hash keeps the lookup cheap and indexable.
    return hashlib.sha256(token.encode()).hexdigest()
