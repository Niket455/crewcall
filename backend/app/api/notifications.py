"""The caller's own notifications (the bell in the web app)."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, SessionDep
from app.demo import demo_allowed
from app.schemas.notifications import MarkedRead, NotificationOut, UnreadCount, notification_out
from app.services import notifications as notification_service

router = APIRouter(prefix="/notifications", tags=["notifications"])

Limit = Annotated[int, Query(ge=1, le=200)]
Before = Annotated[datetime | None, Query(description="Return entries older than this (paging)")]


@router.get("", response_model=list[NotificationOut])
async def list_notifications(
    user: CurrentUser,
    session: SessionDep,
    unread: bool = False,
    limit: Limit = 50,
    before: Before = None,
):
    """Newest first. `unread=true` hides ones already read."""
    rows = await notification_service.list_notifications(
        session, user, unread_only=unread, limit=limit, before=before
    )
    return [notification_out(*row) for row in rows]


@router.get("/unread-count", response_model=UnreadCount)
async def unread_count(user: CurrentUser, session: SessionDep):
    """For the badge on the bell: cheap to poll."""
    return UnreadCount(unread=await notification_service.unread_count(session, user))


# Declared before /{notification_id}/read: not needed for routing, but keeps the "all" form first.
@router.post("/read-all", response_model=MarkedRead)
@demo_allowed
async def mark_all_read(user: CurrentUser, session: SessionDep):
    return MarkedRead(marked_read=await notification_service.mark_all_read(session, user))


@router.post("/{notification_id}/read", response_model=NotificationOut)
@demo_allowed
async def mark_read(notification_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return notification_out(*await notification_service.mark_read(session, user, notification_id))
