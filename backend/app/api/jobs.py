"""Background jobs (AI work). Features start them from their own endpoints; this one follows
them."""

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, SessionDep
from app.schemas.jobs import JobOut
from app.services import jobs as job_service

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobOut)
async def get_job(job_id: uuid.UUID, user: CurrentUser, session: SessionDep):
    """Only the person who asked can see a job (anyone else gets 404). Poll it, or wait for the
    live `job` message, until `status` is done or failed."""
    return await job_service.get_job(session, user, job_id)
