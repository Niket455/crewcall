"""Evals: is the AI's work any good? (docs/ai.md, "Evals").

`evals/plan_draft.py` holds the "Draft with AI" cases' format, the scorers and the report.
The cases live in `evals/cases/plan_draft/*.json`, each with the last recorded Gemini answer.
CI replays the recordings (tests/test_ai_evals.py); `scripts/ai_eval.py` makes new ones.
"""
