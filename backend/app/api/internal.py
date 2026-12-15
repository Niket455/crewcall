"""Endpoints for our own infrastructure, not for users: pg_cron calls them (see cron.sql).

Protected by a shared secret in the X-Internal-Secret header instead of a user token: the caller
is a database job, not a person. compare_digest takes the same time whatever the input, so the
secret can't be guessed one character at a time from response timings.
"""

import secrets
import time
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel

from app.api.deps import SessionDep
from app.config import get_settings
from app.services import demo
from app.services.scan import run_scan


def require_internal_secret(
    x_internal_secret: Annotated[str | None, Header()] = None,
) -> None:
    expected = get_settings().internal_secret
    if x_internal_secret is None or not secrets.compare_digest(
        x_internal_secret.encode(), expected.encode()
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")


router = APIRouter(
    prefix="/internal", tags=["internal"], dependencies=[Depends(require_internal_secret)]
)


class ScanResult(BaseModel):
    skipped: bool  # true when another scan was already running
    created: dict[str, int]  # new notifications per kind
    took_ms: int


@router.post("/scan", response_model=ScanResult)
async def scan(session: SessionDep):
    """Create the reminders that are due now. Safe to call any number of times."""
    started = time.perf_counter()
    counts = await run_scan(session, datetime.now(UTC))
    took_ms = round((time.perf_counter() - started) * 1000)
    return ScanResult(skipped=counts is None, created=counts or {}, took_ms=took_ms)


class DemoRebuilt(BaseModel):
    skipped: bool  # true when another rebuild was already running
    tasks: int
    took_ms: int


@router.post("/demo/rebuild", response_model=DemoRebuilt)
async def rebuild_demo(session: SessionDep):
    """Replace the public demo's wedding with a fresh one. The first call creates the demo."""
    started = time.perf_counter()
    result = await demo.rebuild(session)
    took_ms = round((time.perf_counter() - started) * 1000)
    return DemoRebuilt(skipped=result is None, tasks=result.tasks if result else 0, took_ms=took_ms)
