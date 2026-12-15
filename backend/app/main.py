"""FastAPI entry point. Run with: uvicorn app.main:app --reload"""

import asyncio
import contextlib
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import (
    auth,
    comments,
    dashboard,
    events,
    internal,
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


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Listen for changes as long as the server runs. If the database is down at startup the API
    still starts; the listener keeps retrying and /ws turns clients away until it succeeds."""
    app.state.hub = Hub()
    listener = Listener(app.state.hub, get_settings().psycopg_dsn, get_sessionmaker())
    task = asyncio.create_task(listener.run())
    yield
    task.cancel()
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
