"""Comments and activity history."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi import status as http_status

from app.api.deps import CurrentUser, SessionDep
from app.demo import demo_allowed
from app.models import ActivityLog, Comment, User
from app.schemas.comments import ActivityOut, CommentIn, CommentOut
from app.services import activity as activity_service
from app.services import comments as comment_service

router = APIRouter()

Limit = Annotated[int, Query(ge=1, le=200)]
Before = Annotated[datetime | None, Query(description="Return entries older than this (paging)")]


def comment_out(comment: Comment, author: User | None) -> CommentOut:
    return CommentOut(
        id=comment.id,
        task_id=comment.task_id,
        author_id=comment.author_id,
        author_name=author.full_name if author else None,
        body=comment.body,
        created_at=comment.created_at,
        edited_at=comment.edited_at,
    )


def activity_out(entry: ActivityLog, actor: User | None) -> ActivityOut:
    return ActivityOut(
        id=entry.id,
        team_id=entry.team_id,
        event_id=entry.event_id,
        task_id=entry.task_id,
        actor_id=entry.actor_id,
        actor_name=actor.full_name if actor else None,
        action=entry.action,
        details=entry.details,
        created_at=entry.created_at,
    )


# --- comments -----------------------------------------------------------------------------------


@router.post(
    "/tasks/{task_id}/comments",
    response_model=CommentOut,
    status_code=http_status.HTTP_201_CREATED,
    tags=["comments"],
)
@demo_allowed
async def add_comment(task_id: uuid.UUID, data: CommentIn, user: CurrentUser, session: SessionDep):
    return comment_out(*await comment_service.add_comment(session, user, task_id, data.body))


@router.get("/tasks/{task_id}/comments", response_model=list[CommentOut], tags=["comments"])
async def list_comments(
    task_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    limit: Limit = 50,
    before: Before = None,
):
    """The newest `limit` comments older than `before`, oldest first within the page."""
    rows = await comment_service.list_comments(session, user, task_id, limit=limit, before=before)
    return [comment_out(*row) for row in rows]


@router.patch("/comments/{comment_id}", response_model=CommentOut, tags=["comments"])
@demo_allowed
async def edit_comment(
    comment_id: uuid.UUID, data: CommentIn, user: CurrentUser, session: SessionDep
):
    """Authors only."""
    return comment_out(*await comment_service.edit_comment(session, user, comment_id, data.body))


@router.delete(
    "/comments/{comment_id}", status_code=http_status.HTTP_204_NO_CONTENT, tags=["comments"]
)
async def delete_comment(comment_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> Response:
    """The author, or any planner of the team."""
    await comment_service.delete_comment(session, user, comment_id)
    return Response(status_code=http_status.HTTP_204_NO_CONTENT)


# --- activity -----------------------------------------------------------------------------------


@router.get("/teams/{team_id}/activity", response_model=list[ActivityOut], tags=["activity"])
async def team_activity(
    team_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    limit: Limit = 50,
    before: Before = None,
):
    """Planners only. Newest first."""
    rows = await activity_service.team_activity(session, user, team_id, limit, before)
    return [activity_out(*row) for row in rows]


@router.get("/events/{event_id}/activity", response_model=list[ActivityOut], tags=["activity"])
async def event_activity(
    event_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    limit: Limit = 50,
    before: Before = None,
):
    """Planners see everything; members see entries about their own tasks. Newest first."""
    rows = await activity_service.event_activity(session, user, event_id, limit, before)
    return [activity_out(*row) for row in rows]


@router.get("/tasks/{task_id}/activity", response_model=list[ActivityOut], tags=["activity"])
async def task_activity(
    task_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    limit: Limit = 50,
    before: Before = None,
):
    rows = await activity_service.task_activity(session, user, task_id, limit, before)
    return [activity_out(*row) for row in rows]
