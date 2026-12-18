import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.models import JobError, JobStatus


class JobOut(BaseModel):
    """A background job, as the person who asked sees it. Apps word `error_code` themselves."""

    id: uuid.UUID
    kind: str
    status: JobStatus
    # Only when done. Always a draft: nothing in it is saved until the person approves it.
    result: dict[str, Any] | None
    error_code: JobError | None
    retry_at: datetime | None  # with error_code limit_reached: when asking again can work
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
