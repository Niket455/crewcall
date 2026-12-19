"""FastAPI entry point. Run with: uvicorn app.main:app --reload"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.ai import build_runner
from app.api import (
    ai,
    auth,
    comments,
    dashboard,
    events,
    internal,
    jobs,
    notifications,
    teams,
    workspaces,
    ws,
)
from app.config import get_settings
from app.db import get_sessionmaker
from app.errors import AppError
from app.realtime.hub import Hub
from app.realtime.listener import Listener
from app.worker import Worker

# Our own log lines (app.*) at INFO, e.g. one per model call. Uvicorn only sets up its own loggers;
# without this, Python would print warnings and errors only.
_app_logger = logging.getLogger("app")
if not _app_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
    _app_logger.addHandler(_handler)
    _app_logger.setLevel(logging.INFO)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Listen for changes, and run background jobs when AI is on, as long as the server runs.

    If the database is down at startup the API still starts; the listener keeps retrying and /ws
    turns clients away until it succeeds, and the worker keeps retrying too.
    """
    settings = get_settings()
    app.state.hub = Hub()
    listener = Listener(app.state.hub, settings.psycopg_dsn, get_sessionmaker())
    tasks = [asyncio.create_task(listener.run())]
    ai = build_runner(settings, get_sessionmaker())
    if ai is not None:
        worker = Worker(ai, get_sessionmaker(), concurrency=settings.ai_concurrency)
        tasks.append(asyncio.create_task(worker.run()))
    yield
    for task in tasks:
        task.cancel()
    for task in tasks:
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Crewcall API", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(workspaces.router)
app.include_router(teams.router)
app.include_router(events.router)
app.include_router(dashboard.router)
app.include_router(comments.router)
app.include_router(notifications.router)
app.include_router(jobs.router)
app.include_router(ai.router)
app.include_router(internal.router)
app.include_router(ws.router)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    # Same {"detail": ...} shape FastAPI uses for HTTPException, so clients handle one format.
    return JSONResponse(
        status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "env": get_settings().app_env}
