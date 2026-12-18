"""Make ONE real call to Gemini through the app's own AI layer, and print what was recorded.

For checking a key, a model name or the SDK after an upgrade. Never run in CI. It spends one call
of the day's quota and writes one ai_generations row to DATABASE_URL (your local database).

    python scripts/ai_smoke.py                 # uses AI_MODEL from .env
    python scripts/ai_smoke.py --model gemini-3.6-flash

Needs GEMINI_API_KEY in .env (from Google AI Studio). Run from backend/.
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import BaseModel  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.ai.client import AIError  # noqa: E402
from app.ai.gemini import GeminiClient  # noqa: E402
from app.ai.generate import AIRunner, Caller  # noqa: E402
from app.ai.limits import Limits  # noqa: E402
from app.ai.prompts import Prompt  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import get_engine, get_sessionmaker  # noqa: E402
from app.models import AIGeneration  # noqa: E402


class Ask(BaseModel):
    event: str


class Functions(BaseModel):
    functions: list[str]


SMOKE = Prompt(
    name="smoke",
    version=1,
    system="You help plan Indian weddings. Answer only with JSON in the requested shape.",
    input=Ask,
    output=Functions,
    render=lambda ask: f"Name three functions (ceremonies) of a {ask.event}, in order.",
    example_input=Ask(event="Punjabi wedding"),
    example_output=Functions(functions=["Mehendi", "Sangeet", "Wedding"]),
    check=lambda out, _ask: [] if len(out.functions) == 3 else ["functions: give exactly 3"],
)


async def main(model: str | None) -> int:
    settings = get_settings()
    if not settings.gemini_api_key:
        print("Set GEMINI_API_KEY in .env first (Google AI Studio -> Get API key).")
        return 1
    client = GeminiClient(settings.gemini_api_key, model or settings.ai_model)
    limits = Limits(per_minute=1, per_day=10_000, demo_per_day=0, user_per_hour=1)
    ai = AIRunner(client, get_sessionmaker(), limits)
    print(f"Asking {client.model} ...")
    try:
        answer = await ai.generate(SMOKE, SMOKE.example_input, Caller(user_id=None))
        print("Answer:", answer.functions)
        code = 0
    except AIError as exc:
        print(f"Failed: {type(exc).__name__}: {exc}")
        code = 1
    async with get_sessionmaker()() as session:
        query = select(AIGeneration).order_by(AIGeneration.created_at.desc()).limit(2)
        for row in reversed(list(await session.scalars(query))):
            print(
                f"Recorded: outcome={row.outcome.value} attempt={row.attempt} model={row.model} "
                f"in={row.input_tokens} out={row.output_tokens} ms={row.latency_ms}"
            )
    await get_engine().dispose()
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", help="a Gemini model id; default: AI_MODEL")
    args = parser.parse_args()
    # psycopg's async mode needs the selector loop on Windows (as in seed_dev.py).
    sys.exit(asyncio.run(main(args.model), loop_factory=asyncio.SelectorEventLoop))
