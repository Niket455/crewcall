"""A model that answers from a script: for tests, and for dev without a key (AI_PROVIDER=fake)."""

import inspect
from collections import deque
from collections.abc import Awaitable, Callable, Iterable

from app.ai.client import LLMRequest, LLMResult

# One scripted answer: text, an error to raise, or a function of the request (sync or async).
Answer = str | Exception | Callable[[LLMRequest], str | Awaitable[str]]


class FakeClient:
    model = "fake"

    def __init__(self, answers: Iterable[Answer] = ()) -> None:
        """With no answers left, it gives the prompt's example, which is always valid."""
        self.answers: deque[Answer] = deque(answers)
        self.requests: list[LLMRequest] = []

    async def complete(self, request: LLMRequest) -> LLMResult:
        self.requests.append(request)
        answer: Answer = self.answers.popleft() if self.answers else request.example
        if isinstance(answer, Exception):
            raise answer
        if callable(answer):
            answer = answer(request)
            if inspect.isawaitable(answer):
                answer = await answer
        text = str(answer)
        words = sum(len(m.text.split()) for m in request.messages)
        return LLMResult(text=text, model=self.model, input_tokens=words, output_tokens=len(text))
