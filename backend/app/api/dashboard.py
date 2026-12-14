"""The planner dashboard (Phase 3 slice 6)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter

from app.api.deps import CurrentUser, SessionDep
from app.schemas.dashboard import TeamDashboardOut
from app.services import dashboard as dashboard_service

router = APIRouter(tags=["dashboard"])


@router.get("/teams/{team_id}/dashboard", response_model=TeamDashboardOut)
async def team_dashboard(team_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Planners only: per-event counts (late, at risk, stuck, not given out, done of total),
    progress per function, and the most urgent tasks across the team's unfinished events."""
    return await dashboard_service.team_dashboard(session, user, team_id, datetime.now(UTC))
