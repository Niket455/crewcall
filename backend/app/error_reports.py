"""Error reports to Sentry (docs/phase-6-hardening.md, section 5.2). Off unless SENTRY_DSN is set.

What gets sent: an unhandled error in a request (logged by the request-id middleware on
`app.errors`), and any other `logger.exception` / `logger.error`, such as a crashing background
job. Our own AppErrors (404, 403, 409, 422) are answers, not errors, and never get here.

What never gets sent is decided twice, because the SDK's defaults collect a lot (sentry-sdk 3:
user identity, request bodies, local variables, SQL values, AI inputs and outputs):
1. `DATA_COLLECTION` switches each of those off at the source;
2. `scrub()` (before_send) keeps only what we chose, whatever an integration added: the method
   and route template of the request, tags from the log context (request_id, user uuid, job_id),
   allowed log fields, and exception messages except the database's, which quote values.
"""

import logging
import os
from typing import Any

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration, ignore_logger_for_events

from app import logs
from app.config import Settings

DATA_COLLECTION: Any = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_headers": {"request": {"mode": "allowlist", "terms": ["user-agent"]}},
    "http_bodies": [],
    "url_query_params": {"mode": "off"},
    "gen_ai": {"inputs": False, "outputs": False},
    "database_query_data": False,
    "queues": False,
    "stack_frame_variables": False,  # an AI call's locals hold the prompt text
}
# "Key (email)=(asha@example.com) already exists": database errors quote the values they failed on.
HIDDEN_MESSAGE_MODULES = ("sqlalchemy", "psycopg")
HIDDEN = "(hidden: database errors can quote personal data)"


def init(settings: Settings) -> bool:
    """Start reporting, if a DSN is set. True if it did."""
    if not settings.sentry_dsn:
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        release=os.environ.get("RENDER_GIT_COMMIT") or None,  # set by Render on each deploy
        data_collection=DATA_COLLECTION,
        traces_sample_rate=0,  # errors only: no performance data, whose spans could carry SQL
        before_send=scrub,
        # Error lines become events; no lines go to Sentry's own log store (level=None): Render
        # keeps the logs. Info lines stay breadcrumbs, so an event shows what led up to it.
        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR)],
    )
    # A 500's access line is at error level too; the error itself is already reported.
    ignore_logger_for_events("app.access")
    return True


def scrub(event: dict, _hint: dict | None = None) -> dict:
    """Keep only what we decided to send. Pure, so it can be tested without Sentry."""
    # The request: method and browser only. No URL (the event's transaction is the route
    # template), no query string, cookies, other headers or body.
    request = event.get("request") or {}
    headers = {key.lower(): value for key, value in (request.get("headers") or {}).items()}
    event["request"] = {key: request[key] for key in ("method",) if key in request}
    if "user-agent" in headers:
        event["request"]["headers"] = {"User-Agent": headers["user-agent"]}

    context = logs.current()
    tags = event.setdefault("tags", {})
    user_id = None
    if context is not None:
        for name in ("request_id", "job_id"):
            if (value := getattr(context, name)) is not None:
                tags[name] = str(value)
        if context.demo:
            tags["demo"] = "true"
        user_id = context.user_id
    event["user"] = {"id": str(user_id)} if user_id else {}

    extra = event.get("extra") or {}
    event["extra"] = {key: value for key, value in extra.items() if key in logs.FIELDS}

    for exception in (event.get("exception") or {}).get("values") or []:
        if str(exception.get("module") or "").startswith(HIDDEN_MESSAGE_MODULES):
            exception["value"] = HIDDEN
    for breadcrumb in (event.get("breadcrumbs") or {}).get("values") or []:
        breadcrumb.pop("data", None)  # e.g. outgoing HTTP calls with their URLs
    return event
