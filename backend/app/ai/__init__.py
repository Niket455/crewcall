"""The AI layer (docs/ai.md): one way to call a model (generate.py), behind which sits Gemini or a
fake. Features build on `AIRunner.generate()` and background jobs (services/jobs.py)."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.client import LLMClient
from app.ai.generate import AIRunner
from app.ai.limits import Limits
from app.config import Settings


def build_client(settings: Settings) -> LLMClient | None:
    """The model the settings ask for; None when AI is off."""
    if settings.ai_provider == "gemini":
        # Imported here: the SDK is only loaded (and its memory spent) when it is used.
        from app.ai.gemini import GeminiClient

        return GeminiClient(settings.gemini_api_key, settings.ai_model)
    if settings.ai_provider == "fake":
        from app.ai.fake import FakeClient

        return FakeClient()
    return None


def build_runner(settings: Settings, sessions: async_sessionmaker[AsyncSession]) -> AIRunner | None:
    client = build_client(settings)
    if client is None:
        return None
    return AIRunner(client, sessions, Limits.from_settings(settings))
