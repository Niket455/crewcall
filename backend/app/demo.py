"""What makes an account a demo account, and what it may do.

Anyone can become one with one tap on the login page (app/services/demo.py), and everyone who does
shares the same two people. So a demo account is refused every change by default; the few things
visitors may do are marked `@demo_allowed` at the route. An endpoint added later is closed to the
demo until someone decides otherwise.
"""

from collections.abc import Callable

from fastapi import Request

from app import rate_limit
from app.errors import ForbiddenError

# Nobody can sign up with this domain (services/auth.py), so the address alone says "demo".
DEMO_DOMAIN = "demo.example.com"

_READS = {"GET", "HEAD", "OPTIONS"}


def demo_email(key: str) -> str:
    return f"{key}@{DEMO_DOMAIN}"


def is_demo_email(email: str) -> bool:
    return email.strip().lower().endswith(f"@{DEMO_DOMAIN}")


def demo_allowed[F: Callable](endpoint: F) -> F:
    """Marks a write endpoint that demo accounts may use. Goes below the @router line."""
    endpoint.demo_allowed = True
    return endpoint


def check_demo_request(request: Request) -> None:
    """Called for every request of a demo account, before the endpoint runs."""
    if request.method in _READS:
        return
    if not getattr(request.scope.get("endpoint"), "demo_allowed", False):
        raise ForbiddenError("The demo can't do this. Create your own account to try it.")
    # One count for all visitors: our website passes these calls straight on, so we don't know who
    # sent them. It keeps a script from filling the database before the next rebuild.
    rate_limit.demo_changes.take("demo")
