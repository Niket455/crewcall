"""Prompts are versioned: a changed prompt must get a new version number."""

import dataclasses

import pytest

import app.main  # noqa: F401  (imports every feature, so every prompt is registered)
from app.ai import prompts
from app.ai.prompts import PROMPTS, register
from tests.ai_samples import SAMPLE, Answer

# (name, version) -> fingerprint. When a prompt changes, give it the next version number and add
# a line here; never edit a line. Old versions stay listed, so the record keeps its meaning.
KNOWN: dict[tuple[str, int], str] = {
    ("plan_draft", 1): "c392de9c65584ff2",
    ("plan_draft", 2): "635be81992b547ed",
}


def test_every_prompt_change_has_a_new_version() -> None:
    for prompt in PROMPTS.values():
        fingerprint = prompt.fingerprint()
        assert KNOWN.get((prompt.name, prompt.version)) == fingerprint, (
            f"{prompt.name} v{prompt.version} changed (or is new). If that's on purpose, give it "
            f"version {prompt.version + 1} and add ({prompt.name!r}, {prompt.version + 1}): "
            f"{fingerprint!r} to KNOWN in this file."
        )


@pytest.mark.parametrize(
    "change",
    [
        {"system": "You list things. Be brief."},
        {"render": lambda q: f"Name {q.count} {q.topic}."},
        {"temperature": 0.7},
    ],
)
def test_the_fingerprint_sees_every_change(change) -> None:
    assert dataclasses.replace(SAMPLE, **change).fingerprint() != SAMPLE.fingerprint()


def test_a_new_output_shape_changes_the_fingerprint() -> None:
    class Longer(Answer):
        note: str

    assert dataclasses.replace(SAMPLE, output=Longer).fingerprint() != SAMPLE.fingerprint()


def test_register_refuses_a_second_prompt_of_the_same_name(monkeypatch) -> None:
    monkeypatch.setattr(prompts, "PROMPTS", {})
    register(SAMPLE)
    with pytest.raises(ValueError, match="twice"):
        register(dataclasses.replace(SAMPLE, version=2))


def test_register_refuses_an_example_that_fails_its_own_check(monkeypatch) -> None:
    monkeypatch.setattr(prompts, "PROMPTS", {})
    with pytest.raises(ValueError, match="example"):
        register(dataclasses.replace(SAMPLE, example_output=Answer(items=["red"])))
