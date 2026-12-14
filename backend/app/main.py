"""FastAPI entry point. Run with: uvicorn app.main:app --reload"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import auth, comments, dashboard, events, internal, notifications, teams, workspaces
from app.config import get_settings
from app.errors import AppError

app = FastAPI(title="Crewcall API")
app.include_router(auth.router)
app.include_router(workspaces.router)
app.include_router(teams.router)
app.include_router(events.router)
app.include_router(dashboard.router)
app.include_router(comments.router)
app.include_router(notifications.router)
app.include_router(internal.router)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    # Same {"detail": ...} shape FastAPI uses for HTTPException, so clients handle one format.
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "env": get_settings().app_env}
