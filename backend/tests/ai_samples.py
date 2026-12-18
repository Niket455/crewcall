"""A tiny prompt for testing the AI layer without any real feature. Not registered in PROMPTS."""

from pydantic import BaseModel

from app.ai.prompts import Prompt


class Question(BaseModel):
    topic: str
    count: int


class Answer(BaseModel):
    items: list[str]


def _check(answer: Answer, question: Question) -> list[str]:
    if len(answer.items) != question.count:
        return [f"items: give exactly {question.count} items, not {len(answer.items)}"]
    return []


SAMPLE = Prompt(
    name="sample",
    version=1,
    system="You list things.",
    input=Question,
    output=Answer,
    render=lambda q: f"List {q.count} {q.topic}.",
    example_input=Question(topic="colours", count=2),
    example_output=Answer(items=["red", "blue"]),
    check=_check,
)

GOOD = '{"items": ["red", "blue"]}'
