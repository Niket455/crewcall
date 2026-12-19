"""Events, functions and tasks.

URLs nest only as deep as needed to create or list things (/teams/{id}/events,
/events/{id}/tasks); a single item is addressed by its own id (/tasks/{id}).
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi import status as http_status

from app.api.deps import CurrentUser, SessionDep
from app.demo import demo_allowed
from app.models import TaskStatus
from app.risk import Risk
from app.schemas.events import (
    EventCreate,
    EventOut,
    EventUpdate,
    FunctionCreate,
    FunctionOut,
    FunctionUpdate,
    MyTaskOut,
    TaskCreate,
    TaskOut,
    TaskUpdate,
)
from app.services import events as event_service
from app.services import tasks as task_service

router = APIRouter()
NO_CONTENT = http_status.HTTP_204_NO_CONTENT


# --- events -------------------------------------------------------------------------------------


@router.post(
    "/teams/{team_id}/events",
    response_model=EventOut,
    status_code=http_status.HTTP_201_CREATED,
    tags=["events"],
)
async def create_event(
    team_id: uuid.UUID, data: EventCreate, user: CurrentUser, session: SessionDep
):
    return await event_service.create_event(session, user, team_id, data)


@router.get("/teams/{team_id}/events", response_model=list[EventOut], tags=["events"])
async def list_events(team_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await event_service.list_events(session, user, team_id)


@router.get("/events/{event_id}", response_model=EventOut, tags=["events"])
async def get_event(event_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await event_service.get_event(session, user, event_id)


@router.patch("/events/{event_id}", response_model=EventOut, tags=["events"])
async def update_event(
    event_id: uuid.UUID, data: EventUpdate, user: CurrentUser, session: SessionDep
):
    changes = data.model_dump(exclude_unset=True)
    return await event_service.update_event(session, user, event_id, changes)


@router.delete("/events/{event_id}", status_code=NO_CONTENT, tags=["events"])
async def delete_event(event_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> Response:
    await event_service.delete_event(session, user, event_id)
    return Response(status_code=NO_CONTENT)


# --- functions ----------------------------------------------------------------------------------


@router.post(
    "/events/{event_id}/functions",
    response_model=FunctionOut,
    status_code=http_status.HTTP_201_CREATED,
    tags=["functions"],
)
async def create_function(
    event_id: uuid.UUID, data: FunctionCreate, user: CurrentUser, session: SessionDep
):
    return await event_service.create_function(session, user, event_id, data)


@router.get("/events/{event_id}/functions", response_model=list[FunctionOut], tags=["functions"])
async def list_functions(event_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await event_service.list_functions(session, user, event_id)


@router.patch("/functions/{function_id}", response_model=FunctionOut, tags=["functions"])
async def update_function(
    function_id: uuid.UUID, data: FunctionUpdate, user: CurrentUser, session: SessionDep
):
    changes = data.model_dump(exclude_unset=True)
    return await event_service.update_function(session, user, function_id, changes)


@router.delete("/functions/{function_id}", status_code=NO_CONTENT, tags=["functions"])
async def delete_function(
    function_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> Response:
    """Deletes the function; its tasks stay on the event."""
    await event_service.delete_function(session, user, function_id)
    return Response(status_code=NO_CONTENT)


# --- tasks --------------------------------------------------------------------------------------


@router.post(
    "/events/{event_id}/tasks",
    response_model=TaskOut,
    status_code=http_status.HTTP_201_CREATED,
    tags=["tasks"],
)
@demo_allowed
async def create_task(
    event_id: uuid.UUID, data: TaskCreate, user: CurrentUser, session: SessionDep
):
    return await task_service.create_task(session, user, event_id, data)


@router.get("/events/{event_id}/tasks", response_model=list[TaskOut], tags=["tasks"])
async def list_event_tasks(
    event_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    function_id: uuid.UUID | None = None,
    status: TaskStatus | None = None,
    assignee_id: uuid.UUID | None = None,
    risk: Risk | None = None,
):
    """Planners get all tasks (filterable); members only get tasks assigned to them.

    `risk=at_risk` or `risk=overdue` keeps only tasks in that state right now."""
    return await task_service.list_event_tasks(
        session,
        user,
        event_id,
        function_id=function_id,
        status=status,
        assignee_id=assignee_id,
        risk=risk,
    )


# Declared before /tasks/{task_id} so "mine" isn't parsed as a task id.
@router.get("/tasks/mine", response_model=list[MyTaskOut], tags=["tasks"])
async def list_my_tasks(
    user: CurrentUser,
    session: SessionDep,
    done: Annotated[
        bool, Query(description="false: all open tasks; true: done ones, paged")
    ] = False,
    limit: Annotated[int, Query(ge=1, le=200, description="Done tasks only")] = 50,
    before: Annotated[
        datetime | None,
        Query(description="Done tasks finished before this (paging: the oldest completed_at)"),
    ] = None,
):
    """'My Tasks', across all my teams: open tasks soonest due first (all of them), or with
    done=true my done tasks, most recently finished first, a page at a time."""
    rows = await task_service.list_my_tasks(session, user, done=done, limit=limit, before=before)
    return [
        MyTaskOut(
            **TaskOut.model_validate(task).model_dump(exclude={"risk"}),
            event_name=event.name,
            event_timezone=event.timezone,
            team_id=team.id,
            team_name=team.name,
            function_name=function_name,
            my_role=role,
        )
        for task, event, team, function_name, role in rows
    ]


@router.get("/tasks/{task_id}", response_model=TaskOut, tags=["tasks"])
async def get_task(task_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    return await task_service.get_task(session, user, task_id)


@router.patch("/tasks/{task_id}", response_model=TaskOut, tags=["tasks"])
@demo_allowed
async def update_task(task_id: uuid.UUID, data: TaskUpdate, user: CurrentUser, session: SessionDep):
    """Planners may change any field; the assignee may change only `status`."""
    changes = data.model_dump(exclude_unset=True)
    return await task_service.update_task(session, user, task_id, changes)


@router.delete("/tasks/{task_id}", status_code=NO_CONTENT, tags=["tasks"])
async def delete_task(task_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> Response:
    await task_service.delete_task(session, user, task_id)
    return Response(status_code=NO_CONTENT)
