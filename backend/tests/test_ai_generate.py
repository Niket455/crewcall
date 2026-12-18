"""generate(): validation, one repair, errors, the record, the daily limits, and never holding a
database connection while the model thinks. All with the fake model: no network, no key."""

import asyncio
import logging
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.ai import generate as generate_module
from app.ai.client import (
    InvalidOutput,
    LLMRequest,
    ProviderError,
    QuotaExhausted,
    RateLimited,
)
from app.ai.fake import FakeClient
from app.ai.generate import AIRunner, Caller
from app.ai.limits import Limits, day_bounds
from app.models import AIGeneration, AIOutcome
from tests.ai_samples import GOOD, SAMPLE, Answer, Question

QUESTION = Question(topic="colours", count=2)
SOMEONE = Caller(user_id=None)
ROOMY = Limits(per_minute=100, per_day=100, demo_per_day=100, user_per_hour=100)


def runner(committed, *answers, limits: Limits = ROOMY) -> AIRunner:
    return AIRunner(FakeClient(answers), committed.sessions, limits)


async def records(committed) -> list[AIGeneration]:
    async with committed.sessions() as session:
        query = select(AIGeneration).order_by(AIGeneration.created_at)
        return list(await session.scalars(query))


async def test_a_valid_answer_is_returned_and_recorded(committed) -> None:
    ai = runner(committed, GOOD)
    assert await ai.generate(SAMPLE, QUESTION, SOMEONE) == Answer(items=["red", "blue"])

    [request] = ai.client.requests
    assert (request.system, request.output) == ("You list things.", Answer)
    assert request.messages[0].text == "List 2 colours."
    [row] = await records(committed)
    assert (row.prompt_name, row.prompt_version, row.model) == ("sample", 1, "fake")
    assert (row.outcome, row.attempt, row.is_demo) == (AIOutcome.OK, 1, False)
    assert (row.input_text, row.output_text) == ("List 2 colours.", GOOD)
    assert row.input_tokens is not None and row.output_tokens is not None
    assert row.latency_ms >= 0 and row.error is None


async def test_an_invalid_answer_gets_one_repair(committed) -> None:
    ai = runner(committed, "Sure! Here you go: red, blue", GOOD)
    assert await ai.generate(SAMPLE, QUESTION, SOMEONE) == Answer(items=["red", "blue"])

    repair = ai.client.requests[1].messages
    assert [m.role for m in repair] == ["user", "model", "user"]
    assert repair[1].text == "Sure! Here you go: red, blue"
    assert "not valid JSON" in repair[2].text
    first, second = await records(committed)
    assert (first.outcome, first.attempt) == (AIOutcome.INVALID_OUTPUT, 1)
    assert first.error == "The answer is not valid JSON."
    assert (second.outcome, second.attempt) == (AIOutcome.OK, 2)
    assert second.input_text == repair[2].text


async def test_the_prompts_own_check_counts_as_invalid_too(committed) -> None:
    one = '{"items": ["red"]}'
    ai = runner(committed, one, one, GOOD)
    with pytest.raises(InvalidOutput) as raised:
        await ai.generate(SAMPLE, QUESTION, SOMEONE)

    assert raised.value.problems == ["items: give exactly 2 items, not 1"]
    assert "give exactly 2 items" in ai.client.requests[1].messages[-1].text
    assert [r.outcome for r in await records(committed)] == [AIOutcome.INVALID_OUTPUT] * 2
    assert len(ai.client.answers) == 1  # no third try


async def test_a_wrong_shape_names_the_field(committed) -> None:
    ai = runner(committed, '{"things": []}', GOOD)
    await ai.generate(SAMPLE, QUESTION, SOMEONE)
    assert "items: Field required" in ai.client.requests[1].messages[-1].text


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (RateLimited("slow down", retry_after=7), AIOutcome.RATE_LIMITED),
        (ProviderError("503"), AIOutcome.PROVIDER_ERROR),
        (QuotaExhausted("Google says no more today"), AIOutcome.QUOTA_EXHAUSTED),
    ],
)
async def test_a_failed_call_is_recorded_and_raised(committed, error, outcome) -> None:
    with pytest.raises(type(error)):
        await runner(committed, error).generate(SAMPLE, QUESTION, SOMEONE)
    [row] = await records(committed)
    assert (row.outcome, row.output_text, row.input_tokens) == (outcome, None, None)
    assert row.error == str(error)


async def test_a_model_that_never_answers_times_out(committed, monkeypatch) -> None:
    monkeypatch.setattr(generate_module, "CALL_TIMEOUT", 0.05)

    async def forever(_request: LLMRequest) -> str:
        await asyncio.sleep(10)
        return GOOD

    with pytest.raises(ProviderError, match="no answer within"):
        await runner(committed, forever).generate(SAMPLE, QUESTION, SOMEONE)
    [row] = await records(committed)
    assert row.outcome == AIOutcome.PROVIDER_ERROR


async def test_no_database_connection_is_held_while_the_model_thinks(committed) -> None:
    held = []

    def answer(_request: LLMRequest) -> str:
        held.append(committed.engine.pool.checkedout())
        return GOOD

    await runner(committed, answer).generate(SAMPLE, QUESTION, SOMEONE)
    assert held == [0]


async def test_the_daily_limit_stops_calls_before_they_are_made(committed) -> None:
    ai = runner(
        committed, GOOD, GOOD, limits=Limits(100, per_day=1, demo_per_day=1, user_per_hour=9)
    )
    await ai.generate(SAMPLE, QUESTION, SOMEONE)
    with pytest.raises(QuotaExhausted) as raised:
        await ai.generate(SAMPLE, QUESTION, SOMEONE)

    assert len(ai.client.requests) == 1
    assert len(await records(committed)) == 1  # a refused call isn't recorded or counted
    assert raised.value.retry_at == day_bounds(datetime.now(UTC))[1]


async def test_the_demo_has_its_own_smaller_share(committed) -> None:
    limits = Limits(100, per_day=10, demo_per_day=1, user_per_hour=9)
    ai = runner(committed, limits=limits)  # no answers: the fake gives the prompt's example
    visitor = Caller(user_id=None, is_demo=True)
    await ai.generate(SAMPLE, QUESTION, visitor)
    with pytest.raises(QuotaExhausted, match="demo"):
        await ai.generate(SAMPLE, QUESTION, visitor)
    await ai.generate(SAMPLE, QUESTION, SOMEONE)  # real users still have theirs

    assert [r.is_demo for r in await records(committed)] == [True, False]


async def test_each_call_writes_one_log_line(committed, caplog) -> None:
    with caplog.at_level(logging.INFO, logger="app.ai"):
        await runner(committed, GOOD).generate(SAMPLE, QUESTION, SOMEONE)
    [line] = [r.getMessage() for r in caplog.records if r.getMessage().startswith("ai.call")]
    assert "prompt=sample v=1 model=fake outcome=ok attempt=1" in line
