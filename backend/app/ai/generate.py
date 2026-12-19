"""`AIRunner.generate()`: the one way the app gets an answer from a model.

For each call: check today's limits, wait for a free slot this minute, call the model, validate the
answer against the prompt's shape and checks, and record the call in ai_generations, whatever
happened. An invalid answer gets one repair: the model sees its answer and what was wrong with it.

Never call it while holding a database session: a call can take 30 s and the pool has 5
connections. It opens its own short sessions for the limits and the record.
"""

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.client import (
    AIError,
    InvalidOutput,
    LLMClient,
    LLMRequest,
    LLMResult,
    Message,
    ProviderError,
)
from app.ai.limits import Limits, Pacer, check_daily
from app.ai.prompts import Prompt
from app.models import AIGeneration, AIOutcome

logger = logging.getLogger(__name__)

# Our own limit on top of the client's HTTP timeout, so that nothing can hang a job.
CALL_TIMEOUT = 100.0  # just above the Gemini client's own 90 s
MAX_PROBLEMS = 10  # in a repair message; more would only drown the important ones


@dataclass(frozen=True)
class Caller:
    """Who a call is for: the record says so, and the demo has its own daily share."""

    user_id: uuid.UUID | None
    team_id: uuid.UUID | None = None
    is_demo: bool = False
    job_id: uuid.UUID | None = None


class AIRunner:
    """Everything a model call needs, made once when the server starts (see main.py)."""

    def __init__(
        self,
        client: LLMClient,
        sessions: async_sessionmaker[AsyncSession],
        limits: Limits,
        *,
        pacer: Pacer | None = None,
    ) -> None:
        self.client = client
        self.sessions = sessions
        self.limits = limits
        self.pacer = pacer or Pacer(limits.per_minute)

    async def generate[I: BaseModel, O: BaseModel](
        self, prompt: Prompt[I, O], data: I, caller: Caller
    ) -> O:
        messages = [Message("user", prompt.render(data))]
        for attempt in (1, 2):
            result, latency_ms = await self._call(prompt, messages, caller, attempt)
            output, problems = _read(prompt, result.text, data)
            outcome = AIOutcome.OK if output is not None else AIOutcome.INVALID_OUTPUT
            await self._record(
                prompt,
                caller,
                attempt,
                outcome,
                messages,
                latency_ms,
                result=result,
                error=problems,
            )
            if output is not None:
                return output
            if attempt == 2:
                raise InvalidOutput(problems)
            messages = [
                *messages,
                Message("model", result.text),
                Message("user", _repair(problems)),
            ]
        raise AssertionError("unreachable")

    async def _call(
        self, prompt: Prompt, messages: list[Message], caller: Caller, attempt: int
    ) -> tuple[LLMResult, int]:
        """The result and how long it took; or the error, recorded and raised."""
        async with self.sessions() as session:
            await check_daily(session, self.limits, is_demo=caller.is_demo, now=datetime.now(UTC))
        await self.pacer.wait()
        request = LLMRequest(
            system=prompt.system,
            messages=messages,
            output=prompt.output,
            temperature=prompt.temperature,
            max_output_tokens=prompt.max_output_tokens,
            low_thinking=prompt.low_thinking,
            example=prompt.example_output.model_dump_json(),
        )
        started = time.perf_counter()
        try:
            async with asyncio.timeout(CALL_TIMEOUT):
                result = await self.client.complete(request)
        except TimeoutError:
            error: AIError = ProviderError(f"no answer within {CALL_TIMEOUT:.0f} s")
        except AIError as exc:
            error = exc
        else:
            return result, _ms_since(started)
        latency_ms = _ms_since(started)
        await self._record(
            prompt, caller, attempt, error.outcome, messages, latency_ms, error=[str(error)]
        )
        raise error

    async def _record(
        self,
        prompt: Prompt,
        caller: Caller,
        attempt: int,
        outcome: AIOutcome,
        messages: list[Message],
        latency_ms: int,
        *,
        result: LLMResult | None = None,
        error: list[str] | None = None,
    ) -> None:
        row = AIGeneration(
            job_id=caller.job_id,
            user_id=caller.user_id,
            team_id=caller.team_id,
            is_demo=caller.is_demo,
            prompt_name=prompt.name,
            prompt_version=prompt.version,
            model=result.model if result else self.client.model,
            outcome=outcome,
            attempt=attempt,
            input_tokens=result.input_tokens if result else None,
            output_tokens=result.output_tokens if result else None,
            latency_ms=latency_ms,
            input_text=messages[-1].text,
            output_text=result.text if result else None,
            error="; ".join(error) if error else None,
        )
        async with self.sessions() as session:
            session.add(row)
            await session.commit()
        # One line per call, key=value, so Render's log answers "how is the AI doing" at a glance.
        logger.info(
            "ai.call prompt=%s v=%s model=%s outcome=%s attempt=%s in=%s out=%s ms=%s demo=%s",
            *(prompt.name, prompt.version, row.model, outcome.value, attempt),
            *(row.input_tokens, row.output_tokens, latency_ms, caller.is_demo),
        )


def _read[I: BaseModel, O: BaseModel](
    prompt: Prompt[I, O], text: str, data: I
) -> tuple[O | None, list[str]]:
    """The answer as the prompt's output type, or the problems with it."""
    try:
        output = prompt.output.model_validate_json(text)
    except ValidationError as exc:
        problems = [_describe(error) for error in exc.errors()]
        return None, problems[:MAX_PROBLEMS]
    problems = prompt.check(output, data)
    return (None, problems[:MAX_PROBLEMS]) if problems else (output, [])


def _describe(error: dict) -> str:
    if error["type"] == "json_invalid":
        return "The answer is not valid JSON."
    where = ".".join(str(part) for part in error["loc"]) or "the answer"
    return f"{where}: {error['msg']}"


def _repair(problems: list[str]) -> str:
    listed = "\n".join(f"- {problem}" for problem in problems)
    return (
        "Your answer has these problems:\n"
        f"{listed}\n"
        "Reply again with the whole answer, corrected, as JSON in the same shape."
    )


def _ms_since(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
