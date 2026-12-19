"""AI features: whether AI is on, and drafting a plan for an event (docs/ai.md)."""

import uuid

from fastapi import APIRouter
from fastapi import status as http_status

from app.api.deps import CurrentUser, SessionDep
from app.config import get_settings
from app.demo import demo_allowed
from app.schemas.ai import AIStatus, ApplyDraft, DraftApplied, PlanDraftOut, PlanDraftRequest
from app.services import plan_drafts

router = APIRouter(tags=["ai"])


@router.get("/ai", response_model=AIStatus)
async def ai_status(_user: CurrentUser):
    """Apps hide their AI buttons when this says off."""
    return AIStatus(enabled=get_settings().ai_provider != "off")


@router.post(
    "/events/{event_id}/plan-drafts",
    response_model=PlanDraftOut,
    status_code=http_status.HTTP_202_ACCEPTED,
)
@demo_allowed
async def request_plan_draft(
    event_id: uuid.UUID, data: PlanDraftRequest, user: CurrentUser, session: SessionDep
):
    """Planners: ask for a draft of the functions and tasks this event is missing. Answers at
    once; follow it with GET .../plan-drafts/{job_id} (or the live `job` message)."""
    return await plan_drafts.request_draft(session, user, event_id, data.description)


@router.get("/events/{event_id}/plan-drafts/{job_id}", response_model=PlanDraftOut)
async def get_plan_draft(
    event_id: uuid.UUID, job_id: uuid.UUID, user: CurrentUser, session: SessionDep
):
    """The draft once `status` is done: times in UTC, nothing saved yet."""
    return await plan_drafts.get_draft(session, user, event_id, job_id)


@router.post(
    "/events/{event_id}/plan-drafts/{job_id}/apply",
    response_model=DraftApplied,
    status_code=http_status.HTTP_201_CREATED,
)
@demo_allowed
async def apply_plan_draft(
    event_id: uuid.UUID,
    job_id: uuid.UUID,
    data: ApplyDraft,
    user: CurrentUser,
    session: SessionDep,
):
    """Add the kept functions and tasks (possibly renamed) to the plan, all at once, once."""
    return await plan_drafts.apply_draft(session, user, event_id, job_id, data)
