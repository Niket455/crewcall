"""What every model looks like to the rest of the app: one method, our own types, our own errors.

Nothing outside app/ai/gemini.py imports a provider's SDK. Changing provider (or adding one) is a
new file next to it; limits, retries, validation and the record stay the same (generate.py).
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel

from app.models import AIOutcome


@dataclass(frozen=True)
class Message:
    role: Literal["user", "model"]
    text: str


@dataclass(frozen=True)
class LLMRequest:
    system: str
    messages: list[Message]
    # The answer must be JSON in this shape. The provider is asked for it, and generate.py checks
    # it anyway: models still get values wrong.
    output: type[BaseModel]
    temperature: float = 0.2
    max_output_tokens: int = 8192
    # Less "thinking" before answering: faster and cheaper, for tasks that are more listing than
    # reasoning. Providers without such a setting ignore it.
    low_thinking: bool = False
    # A valid answer, for the fake model in dev (it has no other way to know one).
    example: str = field(default="", repr=False)


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str  # the model that answered, which may be more exact than the one asked for
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMClient(Protocol):
    model: str

    async def complete(self, request: LLMRequest) -> LLMResult:
        """Raise one of the AIError subclasses below, never the SDK's own errors."""
        ...


class AIError(Exception):
    """Something kept a call from giving a usable answer."""

    outcome: AIOutcome


class RateLimited(AIError):
    """Too many calls this minute. Worth trying again after `retry_after` seconds."""

    outcome = AIOutcome.RATE_LIMITED

    def __init__(self, message: str = "", retry_after: float | None = None) -> None:
        super().__init__(message or "rate limited")
        self.retry_after = retry_after


class QuotaExhausted(AIError):
    """No more calls today: Google's quota or our own daily limit. Not worth retrying today."""

    outcome = AIOutcome.QUOTA_EXHAUSTED

    def __init__(self, message: str = "", retry_at: datetime | None = None) -> None:
        super().__init__(message or "daily quota used up")
        self.retry_at = retry_at


class ProviderError(AIError):
    """No answer: a server error, a timeout, a network problem. Worth a later retry."""

    outcome = AIOutcome.PROVIDER_ERROR

    def __init__(self, message: str = "", *, retryable: bool = True) -> None:
        """retryable=False: our own mistake (a wrong key or model name); trying again won't help."""
        super().__init__(message or "no answer")
        self.retryable = retryable


class Refused(AIError):
    """The model's safety filters blocked the prompt or the answer. Retrying won't help."""

    outcome = AIOutcome.REFUSED


class InvalidOutput(AIError):
    """The answer was still not what we asked for after one repair."""

    outcome = AIOutcome.INVALID_OUTPUT

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems
