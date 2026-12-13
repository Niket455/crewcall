"""FastAPI entry point. Run with: uvicorn app.main:app --reload"""

from fastapi import FastAPI

from app.api import auth
from app.config import get_settings

app = FastAPI(title="Crewcall API")
app.include_router(auth.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "env": get_settings().app_env}
