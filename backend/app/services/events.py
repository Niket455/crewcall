"""Events and their functions. Planners write; approved team members read."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import InvalidInputError
from app.models import Event, Function, User
from app.schemas.events import EventCreate, FunctionCreate
from app.services import activity, announce
from app.services.access import (
    EventAccess,
    get_event_access,
    get_function_access,
    get_team_access,
)
from app.timeutil import to_utc

NOT_NULLABLE_EVENT = {"name", "timezone", "starts_on", "ends_on"}
NOT_NULLABLE_FUNCTION = {"name", "start_at", "end_at"}


def _reject_nulls(changes: dict[str, Any], fields: set[str]) -> None:
    for field in fields & changes.keys():
        if changes[field] is None:
            raise InvalidInputError(f"{field} can't be empty")


# --- events -------------------------------------------------------------------------------------


async def create_event(
    session: AsyncSession, user: User, team_id: uuid.UUID, data: EventCreate
) -> Event:
    await get_team_access(session, team_id, user, planner=True)
    event = Event(team_id=team_id, **data.model_dump())
    session.add(event)
    await session.flush()
    activity.record(
        session,
        team_id=team_id,
        actor=user,
        action="event.created",
        event_id=event.id,
        name=event.name,
    )
    await announce.event_changed(session, team_id, event.id)
    await session.commit()
    return event


async def list_events(session: AsyncSession, user: User, team_id: uuid.UUID) -> list[Event]:
    await get_team_access(session, team_id, user)
    result = await session.scalars(
        select(Event).where(Event.team_id == team_id).order_by(Event.starts_on, Event.name)
    )
    return list(result)


async def get_event(session: AsyncSession, user: User, event_id: uuid.UUID) -> Event:
    return (await get_event_access(session, event_id, user)).event


async def update_event(
    session: AsyncSession, user: User, event_id: uuid.UUID, changes: dict[str, Any]
) -> Event:
    event = (await get_event_access(session, event_id, user, planner=True)).event
    _reject_nulls(changes, NOT_NULLABLE_EVENT)
    starts_on = changes.get("starts_on", event.starts_on)
    ends_on = changes.get("ends_on", event.ends_on)
    if ends_on < starts_on:
        raise InvalidInputError("ends_on must be on or after starts_on")
    # Note: changing the timezone does not move stored times. They are absolute (UTC) instants;
    # only how they are displayed changes.
    if changed := activity.diff(event, changes):
        activity.record(
            session,
            team_id=event.team_id,
            actor=user,
            action="event.updated",
            event_id=event.id,
            changes=changed,
        )
        await announce.event_changed(session, event.team_id, event.id)
    for field, value in changes.items():
        setattr(event, field, value)
    await session.commit()
    return event


async def delete_event(session: AsyncSession, user: User, event_id: uuid.UUID) -> None:
    event = (await get_event_access(session, event_id, user, planner=True)).event
    # event_id stays NULL on this entry: the event row is about to disappear. The id and name
    # live on in the details, so the history still says what was deleted.
    activity.record(
        session,
        team_id=event.team_id,
        actor=user,
        action="event.deleted",
        deleted_event_id=event.id,
        name=event.name,
    )
    await announce.event_changed(session, event.team_id, event.id)
    await session.delete(event)  # functions and tasks go with it (ON DELETE CASCADE)
    await session.commit()


# --- functions ----------------------------------------------------------------------------------


def _check_times(start_at: datetime, end_at: datetime) -> None:
    if end_at <= start_at:
        raise InvalidInputError("end_at must be after start_at")


async def create_function(
    session: AsyncSession, user: User, event_id: uuid.UUID, data: FunctionCreate
) -> Function:
    access: EventAccess = await get_event_access(session, event_id, user, planner=True)
    tz = access.event.timezone
    function = await add_function(
        session,
        access,
        user,
        name=data.name,
        venue=data.venue or None,
        start_at=to_utc(data.start_at, tz),
        end_at=to_utc(data.end_at, tz),
    )
    await announce.event_changed(session, access.team_id, event_id)
    await session.commit()
    return function


async def add_function(
    session: AsyncSession,
    access: EventAccess,
    user: User,
    *,
    name: str,
    venue: str | None,
    start_at: datetime,
    end_at: datetime,
    **log: Any,
) -> Function:
    """Add a function and its activity entry, without committing or announcing: the caller does,
    once for everything it adds. Times in UTC. `log` goes into the activity entry."""
    _check_times(start_at, end_at)
    function = Function(
        event_id=access.event.id, name=name, venue=venue, start_at=start_at, end_at=end_at
    )
    session.add(function)
    await session.flush()
    activity.record(
        session,
        team_id=access.team_id,
        actor=user,
        action="function.created",
        event_id=access.event.id,
        function_id=function.id,
        name=function.name,
        **log,
    )
    return function


async def list_functions(session: AsyncSession, user: User, event_id: uuid.UUID) -> list[Function]:
    await get_event_access(session, event_id, user)
    result = await session.scalars(
        select(Function).where(Function.event_id == event_id).order_by(Function.start_at)
    )
    return list(result)


async def update_function(
    session: AsyncSession, user: User, function_id: uuid.UUID, changes: dict[str, Any]
) -> Function:
    function, access = await get_function_access(session, function_id, user, planner=True)
    _reject_nulls(changes, NOT_NULLABLE_FUNCTION)
    for field in ("start_at", "end_at"):
        if field in changes:
            changes[field] = to_utc(changes[field], access.event.timezone)
    if "venue" in changes:
        changes["venue"] = changes["venue"] or None
    # Validate the merged result BEFORE touching the object: a rejected update must leave nothing
    # half-applied in the session.
    _check_times(changes.get("start_at", function.start_at), changes.get("end_at", function.end_at))
    if changed := activity.diff(function, changes):
        activity.record(
            session,
            team_id=access.team_id,
            actor=user,
            action="function.updated",
            event_id=function.event_id,
            function_id=function.id,
            changes=changed,
        )
        await announce.event_changed(session, access.team_id, function.event_id)
    for field, value in changes.items():
        setattr(function, field, value)
    await session.commit()
    return function


async def delete_function(session: AsyncSession, user: User, function_id: uuid.UUID) -> None:
    function, access = await get_function_access(session, function_id, user, planner=True)
    activity.record(
        session,
        team_id=access.team_id,
        actor=user,
        action="function.deleted",
        event_id=function.event_id,
        function_id=function.id,
        name=function.name,
    )
    await announce.event_changed(session, access.team_id, function.event_id)
    await session.delete(function)  # its tasks stay, moved to event level (ON DELETE SET NULL)
    await session.commit()
