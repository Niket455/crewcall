"""Shared FastAPI dependencies. Use the Annotated aliases in route signatures."""

import ipaddress
import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app import logs
from app.config import get_settings
from app.db import get_session
from app.demo import check_demo_request
from app.models import User
from app.security import InvalidTokenError, decode_access_token

SessionDep = Annotated[AsyncSession, Depends(get_session)]

# auto_error=False: we raise our own 401 (FastAPI's default is a 403, which is the wrong code).
_bearer = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    request: Request,
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise _unauthorized()
    try:
        user_id = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise _unauthorized() from None
    # One indexed lookup per request: a disabled user is locked out at once, not in 15 minutes.
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    logs.set_user(user.id, user.is_demo)  # every log line of this request names the user
    if user.is_demo:
        check_demo_request(request)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_visitor(
    x_web_secret: Annotated[str | None, Header(include_in_schema=False)] = None,
    x_visitor_ip: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> str:
    """Who to count tries against (app/rate_limit.py): the visitor's address, if our own website
    vouches for it with the shared secret.

    Never X-Forwarded-For: Render passes on what the caller wrote there, so anyone could get fresh
    tries by making up a new address. Everyone who calls the API directly shares one count.
    """
    direct = "direct"
    expected = get_settings().web_proxy_secret
    if x_web_secret is None or not secrets.compare_digest(x_web_secret.encode(), expected.encode()):
        return direct
    try:
        address = ipaddress.ip_address(x_visitor_ip or "")
    except ValueError:
        return direct
    if address.version == 6:
        # One home or phone gets a whole /64 and can switch addresses inside it at will.
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


Visitor = Annotated[str, Depends(get_visitor)]
