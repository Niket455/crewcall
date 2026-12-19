"""Comments on tasks. Whoever can see a task can read and add comments on it."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ForbiddenError, NotFoundError
from app.models import Comment, Task, User
from app.services import activity, announce
from app.services.access import EventAccess, get_task_access


async def _comment_access(
    session: AsyncSession, user: User, comment_id: uuid.UUID
) -> tuple[Comment, Task, EventAccess]:
    comment = await session.get(Comment, comment_id)
    if comment is None:
        raise NotFoundError("Comment not found")
    try:
        task, access = await get_task_access(session, comment.task_id, user)
    except NotFoundError:
        raise NotFoundError("Comment not found") from None
    return comment, task, access


async def add_comment(
    session: AsyncSession, user: User, task_id: uuid.UUID, body: str
) -> tuple[Comment, User]:
    task, access = await get_task_access(session, task_id, user)
    comment = Comment(task_id=task.id, author_id=user.id, body=body)
    session.add(comment)
    await session.flush()  # assigns comment.id for the log entry
    activity.record(
        session,
        team_id=access.team_id,
        actor=user,
        action="comment.added",
        event_id=task.event_id,
        task_id=task.id,
        comment_id=comment.id,
    )
    await announce.comment_changed(session, access.team_id, task)
    await session.commit()
    return comment, user


async def list_comments(
    session: AsyncSession,
    user: User,
    task_id: uuid.UUID,
    *,
    limit: int = 50,
    before: datetime | None = None,
) -> list[tuple[Comment, User | None]]:
    """The newest `limit` comments older than `before`, returned oldest first: a page reads like
    the conversation it is. For earlier ones, pass the oldest created_at you have as `before`."""
    await get_task_access(session, task_id, user)
    query = (
        select(Comment, User)
        .outerjoin(User, User.id == Comment.author_id)
        .where(Comment.task_id == task_id)
        .order_by(Comment.created_at.desc(), Comment.id.desc())
        .limit(limit)
    )
    if before is not None:
        query = query.where(Comment.created_at < before)
    rows = (await session.execute(query)).all()
    return [tuple(row) for row in reversed(rows)]


async def edit_comment(
    session: AsyncSession, user: User, comment_id: uuid.UUID, body: str
) -> tuple[Comment, User]:
    comment, task, access = await _comment_access(session, user, comment_id)
    if comment.author_id != user.id:
        raise ForbiddenError("You can only edit your own comments")
    if comment.body != body:
        comment.body = body
        comment.edited_at = datetime.now(UTC)
        await announce.comment_changed(session, access.team_id, task)
    await session.commit()
    return comment, user


async def delete_comment(session: AsyncSession, user: User, comment_id: uuid.UUID) -> None:
    comment, task, access = await _comment_access(session, user, comment_id)
    # Authors may delete their own; planners may delete any (moderation).
    if comment.author_id != user.id and not access.team.is_planner:
        raise ForbiddenError("You can only delete your own comments")
    await announce.comment_changed(session, access.team_id, task)
    await session.delete(comment)
    await session.commit()
