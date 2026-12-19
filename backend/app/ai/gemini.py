"""Gemini through Google's SDK. The only file that imports it: everything it can raise is turned
into our own errors (client.py) here."""

import re
from typing import Any

import httpx2
from google import genai
from google.genai import errors, types

from app.ai.client import (
    LLMRequest,
    LLMResult,
    ProviderError,
    QuotaExhausted,
    RateLimited,
    Refused,
)

# A 60-task plan is ~6,000 output tokens; at Flash speeds that can take most of a minute.
TIMEOUT_MS = 90_000

# Finish reasons that mean "blocked", not "done".
_BLOCKED = {
    types.FinishReason.SAFETY,
    types.FinishReason.BLOCKLIST,
    types.FinishReason.PROHIBITED_CONTENT,
    types.FinishReason.SPII,
    types.FinishReason.RECITATION,
}


class GeminiClient:
    def __init__(self, api_key: str, model: str) -> None:
        self.model = model
        # No retry_options: the SDK then tries once. Retries are ours (the job worker), so that
        # they respect our limits and show up in the record.
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS)
        )

    async def complete(self, request: LLMRequest) -> LLMResult:
        config = types.GenerateContentConfig(
            system_instruction=request.system,
            temperature=request.temperature,
            max_output_tokens=request.max_output_tokens,
            response_mime_type="application/json",
            response_schema=request.output,
            thinking_config=(
                types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
                if request.low_thinking
                else None
            ),
        )
        contents = [
            types.Content(role=m.role, parts=[types.Part(text=m.text)]) for m in request.messages
        ]
        try:
            response = await self._client.aio.models.generate_content(
                model=self.model, contents=contents, config=config
            )
        except errors.APIError as exc:
            raise _our_error(exc) from None
        except httpx2.HTTPError as exc:  # timeouts and network problems
            raise ProviderError(f"no answer from Gemini ({type(exc).__name__})") from None

        feedback = response.prompt_feedback
        if feedback is not None and feedback.block_reason is not None:
            raise Refused(f"prompt blocked: {feedback.block_reason}")
        if not response.candidates:
            raise Refused("no answer given")
        finish = response.candidates[0].finish_reason
        if finish in _BLOCKED:
            raise Refused(f"answer blocked: {finish}")
        usage = response.usage_metadata
        return LLMResult(
            text=response.text or "",
            model=response.model_version or self.model,
            input_tokens=usage.prompt_token_count if usage else None,
            output_tokens=usage.candidates_token_count if usage else None,
        )


def _our_error(exc: errors.APIError) -> Exception:
    # The message never contains the key; it can contain bits of our prompt, so keep it short.
    message = f"Gemini {exc.code} {exc.status or ''}: {(exc.message or '')[:200]}".strip()
    if exc.code == 429:
        details = _details(exc.details)
        if any("PerDay" in quota for quota in _quota_ids(details)):
            return QuotaExhausted(message)
        return RateLimited(message, retry_after=_retry_delay(details))
    if exc.code is not None and exc.code >= 500:
        return ProviderError(message)
    # Any other 4xx is our mistake (a wrong key, an unknown model, a schema Gemini rejects):
    # retrying would fail the same way.
    return ProviderError(message, retryable=False)


def _details(body: Any) -> list[dict[str, Any]]:
    """The google.rpc details of an error body: {"error": {"details": [...]}}."""
    if not isinstance(body, dict):
        return []
    details = body.get("error", body).get("details", [])
    return [d for d in details if isinstance(d, dict)] if isinstance(details, list) else []


def _quota_ids(details: list[dict[str, Any]]) -> list[str]:
    return [
        str(violation.get("quotaId", ""))
        for detail in details
        if detail.get("@type", "").endswith("QuotaFailure")
        for violation in detail.get("violations", [])
        if isinstance(violation, dict)
    ]


def _retry_delay(details: list[dict[str, Any]]) -> float | None:
    """RetryInfo's "retryDelay": "37s" (may have decimals)."""
    for detail in details:
        if detail.get("@type", "").endswith("RetryInfo"):
            match = re.fullmatch(r"(\d+(?:\.\d+)?)s", str(detail.get("retryDelay", "")))
            if match:
                return float(match.group(1))
    return None
