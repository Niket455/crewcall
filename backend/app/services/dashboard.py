"""The planner dashboard for one team: counts per event and a "Needs you now" list.

Planners only. Covers events that haven't finished yet (ends_on >= today in each event's own
timezone): late tasks from last month's wedding are noise. After the access check, five queries
however many events the team has: the events, then the four numbered below. "Late" and "at risk"
come from `risk_condition`, so they mean exactly what the board's badges mean.
"""

import uuid
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import Date, case, cast, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Function, Task, TaskStatus, User
from app.risk import Risk, risk_condition
from app.schemas.dashboard import (
    AttentionItem,
    AttentionReason,
    EventSummary,
    FunctionProgress,
    TeamDashboardOut,
)
from app.schemas.events import TaskOut
from app.services.access import get_team_access

ATTENTION_LIMIT = 20
# Early in planning nearly everything is unassigned; only list the ones that are getting close.
# The counts still include every unassigned task.
NOT_GIVEN_OUT_WINDOW = timedelta(hours=48)

REASON_ORDER = [
    AttentionReason.LATE,
    AttentionReason.STUCK,
    AttentionReason.AT_RISK,
    AttentionReason.NOT_GIVEN_OUT,
]


async def team_dashboard(
    session: AsyncSession, user: User, team_id: uuid.UUID, now: datetime
) -> TeamDashboardOut:
    await get_team_access(session, team_id, user, planner=True)

    local_today = cast(func.timezone(Event.timezone, literal(now)), Date)
    events = list(
        await session.scalars(
            select(Event)
            .where(Event.team_id == team_id, Event.ends_on >= local_today)
            .order_by(Event.starts_on, Event.name)
        )
    )
    if not events:
        return TeamDashboardOut(events=[], needs_attention=[], needs_attention_total=0)
    event_ids = [e.id for e in events]

    is_done = Task.status == TaskStatus.DONE
    late = risk_condition(Risk.OVERDUE, now)
    at_risk = risk_condition(Risk.AT_RISK, now)
    stuck = Task.status == TaskStatus.BLOCKED
    not_given_out = Task.assignee_id.is_(None) & ~is_done

    # 1. Counts per event.
    counts = {
        row.event_id: row
        for row in await session.execute(
            select(
                Task.event_id,
                func.count().label("total"),
                func.count().filter(is_done).label("done"),
                func.count().filter(late).label("late"),
                func.count().filter(at_risk).label("at_risk"),
                func.count().filter(stuck).label("stuck"),
                func.count().filter(not_given_out).label("not_given_out"),
            )
            .where(Task.event_id.in_(event_ids))
            .group_by(Task.event_id)
        )
    }

    # 2 + 3. Progress per function (every function, even with no tasks yet), event-wide last.
    functions = list(
        await session.scalars(
            select(Function)
            .where(Function.event_id.in_(event_ids))
            .order_by(Function.start_at, Function.name)
        )
    )
    per_part = {
        (row.event_id, row.function_id): (row.total, row.done)
        for row in await session.execute(
            select(
                Task.event_id,
                Task.function_id,
                func.count().label("total"),
                func.count().filter(is_done).label("done"),
            )
            .where(Task.event_id.in_(event_ids))
            .group_by(Task.event_id, Task.function_id)
        )
    }
    progress: dict[uuid.UUID, list[FunctionProgress]] = defaultdict(list)
    for f in functions:
        total, done = per_part.get((f.event_id, f.id), (0, 0))
        progress[f.event_id].append(
            FunctionProgress(function_id=f.id, name=f.name, total=total, done=done)
        )
    for event_id in event_ids:
        if (event_id, None) in per_part:
            total, done = per_part[(event_id, None)]
            progress[event_id].append(
                FunctionProgress(function_id=None, name=None, total=total, done=done)
            )

    summaries = []
    for event in events:
        row = counts.get(event.id)
        summaries.append(
            EventSummary(
                event_id=event.id,
                total=row.total if row else 0,
                done=row.done if row else 0,
                late=row.late if row else 0,
                at_risk=row.at_risk if row else 0,
                stuck=row.stuck if row else 0,
                not_given_out=row.not_given_out if row else 0,
                functions=progress[event.id],
            )
        )

    # 4. "Needs you now": late, then stuck, then at risk, then not given out and due soon.
    # Each task appears once, under its most urgent reason. The window count is taken before
    # LIMIT, so it is the full total.
    not_given_out_soon = (
        not_given_out & Task.due_at.is_not(None) & (Task.due_at <= now + NOT_GIVEN_OUT_WINDOW)
    )
    rank = case((late, 0), (stuck, 1), (at_risk, 2), else_=3)
    rows = (
        await session.execute(
            select(
                Task,
                Event.name,
                Event.timezone,
                Function.name,
                rank.label("rank"),
                func.count().over().label("total"),
            )
            .join(Event, Event.id == Task.event_id)
            .outerjoin(Function, Function.id == Task.function_id)
            .where(Task.event_id.in_(event_ids), late | stuck | at_risk | not_given_out_soon)
            .order_by(rank, Task.due_at.asc().nulls_last(), Task.created_at)
            .limit(ATTENTION_LIMIT)
        )
    ).all()
    items = [
        AttentionItem(
            **TaskOut.model_validate(task).model_dump(exclude={"risk"}),
            reason=REASON_ORDER[rank_value],
            event_name=event_name,
            event_timezone=event_timezone,
            function_name=function_name,
        )
        for task, event_name, event_timezone, function_name, rank_value, _ in rows
    ]
    return TeamDashboardOut(
        events=summaries,
        needs_attention=items,
        needs_attention_total=rows[0].total if rows else 0,
    )
