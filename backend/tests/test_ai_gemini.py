"""GeminiClient turns Google's answers and errors into ours. The SDK call itself is replaced: no
network, no key."""

import httpx2
import pytest
from google.genai import errors, types

from app.ai.client import (
    LLMRequest,
    Message,
    ProviderError,
    QuotaExhausted,
    RateLimited,
    Refused,
)
from app.ai.gemini import GeminiClient
from tests.ai_samples import GOOD, Answer

REQUEST = LLMRequest(
    system="You list things.", messages=[Message("user", "List 2.")], output=Answer
)


def gemini(monkeypatch, outcome) -> tuple[GeminiClient, list[dict]]:
    """A client whose SDK call returns `outcome` (or raises it), remembering what it was sent."""
    client = GeminiClient(api_key="test-key", model="gemini-test")
    calls: list[dict] = []

    async def generate_content(**kwargs):
        calls.append(kwargs)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(client._client.aio.models, "generate_content", generate_content)
    return client, calls


def response(text: str = GOOD, finish=types.FinishReason.STOP, **kwargs):
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(role="model", parts=[types.Part(text=text)]),
                finish_reason=finish,
            )
        ],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=12, candidates_token_count=34
        ),
        model_version="gemini-test-001",
        **kwargs,
    )


def error_429(*details: dict) -> errors.ClientError:
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": list(details)}}
    return errors.ClientError(429, body)


def quota(quota_id: str) -> dict:
    return {
        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
        "violations": [{"quotaId": quota_id}],
    }


RETRY_IN_37S = {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"}


async def test_an_answer_with_its_numbers(monkeypatch) -> None:
    client, calls = gemini(monkeypatch, response())
    result = await client.complete(REQUEST)

    assert (result.text, result.model) == (GOOD, "gemini-test-001")
    assert (result.input_tokens, result.output_tokens) == (12, 34)
    [call] = calls
    assert call["model"] == "gemini-test"
    assert [(c.role, c.parts[0].text) for c in call["contents"]] == [("user", "List 2.")]
    config = call["config"]
    assert (config.system_instruction, config.response_schema) == ("You list things.", Answer)
    assert config.response_mime_type == "application/json"


async def test_the_daily_quota_is_told_apart_from_the_minute_limit(monkeypatch) -> None:
    per_day = quota("GenerateRequestsPerDayPerProjectPerModel-FreeTier")
    client, _ = gemini(monkeypatch, error_429(per_day, RETRY_IN_37S))
    with pytest.raises(QuotaExhausted):
        await client.complete(REQUEST)

    per_minute = quota("GenerateRequestsPerMinutePerProjectPerModel-FreeTier")
    client, _ = gemini(monkeypatch, error_429(per_minute, RETRY_IN_37S))
    with pytest.raises(RateLimited) as raised:
        await client.complete(REQUEST)
    assert raised.value.retry_after == 37.0


async def test_a_bare_429_is_a_rate_limit_without_a_wait(monkeypatch) -> None:
    client, _ = gemini(monkeypatch, errors.ClientError(429, {"error": {"code": 429}}))
    with pytest.raises(RateLimited) as raised:
        await client.complete(REQUEST)
    assert raised.value.retry_after is None


@pytest.mark.parametrize(
    ("error", "retryable"),
    [
        (errors.ServerError(503, {"error": {"code": 503, "status": "UNAVAILABLE"}}), True),
        (httpx2.ConnectTimeout("too slow"), True),
        # Our mistakes: a wrong key or model name won't get better by trying again.
        (errors.ClientError(400, {"error": {"code": 400, "message": "API key not valid"}}), False),
        (errors.ClientError(404, {"error": {"code": 404, "message": "model not found"}}), False),
    ],
)
async def test_errors_say_whether_trying_again_can_help(monkeypatch, error, retryable) -> None:
    client, _ = gemini(monkeypatch, error)
    with pytest.raises(ProviderError) as raised:
        await client.complete(REQUEST)
    assert raised.value.retryable is retryable
    assert "test-key" not in str(raised.value)


async def test_a_blocked_prompt_or_answer_is_refused(monkeypatch) -> None:
    feedback = types.GenerateContentResponsePromptFeedback(block_reason=types.BlockedReason.SAFETY)
    blocked_prompt = types.GenerateContentResponse(prompt_feedback=feedback)
    for outcome in (blocked_prompt, response(finish=types.FinishReason.SAFETY)):
        client, _ = gemini(monkeypatch, outcome)
        with pytest.raises(Refused):
            await client.complete(REQUEST)


async def test_a_cut_off_answer_is_returned_for_validation_to_judge(monkeypatch) -> None:
    client, _ = gemini(
        monkeypatch, response('{"items": ["re', finish=types.FinishReason.MAX_TOKENS)
    )
    assert (await client.complete(REQUEST)).text == '{"items": ["re'
