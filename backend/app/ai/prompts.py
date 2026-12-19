"""Prompts are versioned code. Every model call records its prompt's name and version, so answers
can be compared across versions (and evals can tell which version got better).

Rule: any change to a prompt's text, its input or its output shape means a new version.
tests/test_ai_prompts.py holds each version's fingerprint and fails if one changes silently.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel


def _no_checks[I: BaseModel, O: BaseModel](_output: O, _data: I) -> list[str]:
    return []


@dataclass(frozen=True)
class Prompt[I: BaseModel, O: BaseModel]:
    name: str
    version: int
    system: str
    input: type[I]
    output: type[O]
    render: Callable[[I], str]  # the user message for this input
    example_input: I
    example_output: O  # valid for example_input; the fake model answers with it
    # Rules Pydantic can't express, such as "every date inside the event". Returns the problems
    # in words the model can act on; empty means fine.
    check: Callable[[O, I], list[str]] = field(default=_no_checks)
    temperature: float = 0.2
    max_output_tokens: int = 8192
    low_thinking: bool = False

    def fingerprint(self) -> str:
        """Changes whenever what the model sees, or what we accept back, changes."""
        parts = [
            self.system,
            self.render(self.example_input),
            json.dumps(self.output.model_json_schema(), sort_keys=True),
            f"{self.temperature} {self.max_output_tokens} {self.low_thinking}",
        ]
        return hashlib.sha256("\n\0\n".join(parts).encode()).hexdigest()[:16]


PROMPTS: dict[str, Prompt] = {}


def register[P: Prompt](prompt: P) -> P:
    """Add a prompt to PROMPTS (one version per name is live). Call it where the prompt is made."""
    if prompt.name in PROMPTS:
        raise ValueError(f"prompt {prompt.name!r} is registered twice")
    problems = prompt.check(prompt.example_output, prompt.example_input)
    if problems:
        raise ValueError(f"prompt {prompt.name!r}: its example fails its own check: {problems}")
    PROMPTS[prompt.name] = prompt
    return prompt
