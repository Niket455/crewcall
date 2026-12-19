"""Run the plan_draft eval cases against Gemini, score the drafts, and write the report.

Live evals (docs/ai.md, "Evals"). Never in CI: it spends one or two of the day's calls per case
(8 cases, about 10-16 calls; the free tier allows ~20 a day, so split a run over two days with
case names if needed). Calls are paced at 4 a minute and recorded in DATABASE_URL's
ai_generations (your local database).

    python scripts/ai_eval.py                       # all cases -> docs/evals/plan_draft_v<N>.md
    python scripts/ai_eval.py punjabi_wedding hinglish
    python scripts/ai_eval.py --record              # also save the answers for the CI replay
    python scripts/ai_eval.py --fake                # try the script without a key (fake answers)

A report from a partial run lists only the cases it ran. Needs GEMINI_API_KEY in .env (Google AI
Studio) unless --fake. Run from backend/.
"""

import argparse
import asyncio
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.client import AIError, LLMRequest, LLMResult  # noqa: E402
from app.ai.fake import FakeClient  # noqa: E402
from app.ai.gemini import GeminiClient  # noqa: E402
from app.ai.generate import AIRunner, Caller  # noqa: E402
from app.ai.limits import Limits  # noqa: E402
from app.ai.plan_draft import PLAN_DRAFT  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import get_engine, get_sessionmaker  # noqa: E402
from evals.plan_draft import (  # noqa: E402
    Recording,
    Result,
    failed_result,
    load_cases,
    render_report,
    save_case,
    score_all,
)

REPO = Path(__file__).resolve().parents[2]
REPORTS = REPO / "docs" / "evals"
FAKE_REPORT = Path(__file__).resolve().parents[1] / "evals" / "fake_report.md"  # git-ignored


class Counting:
    """Wraps the model to count the calls and tokens of one case."""

    def __init__(self, inner) -> None:
        self.inner = inner
        self.model = inner.model
        self.calls: list[LLMResult] = []
        self.attempts = 0

    async def complete(self, request: LLMRequest) -> LLMResult:
        self.attempts += 1
        result = await self.inner.complete(request)
        self.calls.append(result)
        return result


async def main(names: list[str], *, model: str | None, record: bool, fake: bool) -> int:
    settings = get_settings()
    if fake:
        inner = FakeClient()
    elif not settings.gemini_api_key:
        print("Set GEMINI_API_KEY in .env first (Google AI Studio -> Get API key), or use --fake.")
        return 1
    else:
        inner = GeminiClient(settings.gemini_api_key, model or settings.ai_model)
    cases = [c for c in load_cases() if not names or c.name in names]
    today = date.today()
    client = Counting(inner)
    # 4 a minute keeps under the free tier's ~5; fake answers need no pacing.
    limits = Limits(
        per_minute=1000 if fake else 4, per_day=10_000, demo_per_day=0, user_per_hour=1000
    )
    ai = AIRunner(client, get_sessionmaker(), limits)

    results: list[Result] = []
    for case in cases:
        data = case.resolve(today)
        client.attempts, client.calls = 0, []
        print(f"{case.name}: asking {client.model} ...", flush=True)
        started = time.monotonic()
        try:
            draft = await ai.generate(PLAN_DRAFT, data, Caller(user_id=None))
        except AIError as exc:
            seconds = time.monotonic() - started
            error = f"{type(exc).__name__}: {exc}"
            tokens = sum(c.input_tokens + c.output_tokens for c in client.calls)
            result = failed_result(case, data, error, client.attempts, seconds, tokens)
        else:
            seconds = time.monotonic() - started
            tokens = sum(c.input_tokens + c.output_tokens for c in client.calls)
            scores = score_all(draft, data, case.expect, client.attempts)
            result = Result(case, data, draft, client.attempts, seconds, tokens, scores)
            if record and not fake:
                case.recording = Recording(
                    prompt_version=PLAN_DRAFT.version,
                    model=client.calls[-1].model,
                    recorded_on=today,
                    attempts=client.attempts,
                    input=data,
                    output=draft,
                    scores={name: s.passed for name, s in scores.items()},
                )
                save_case(case)
        failed = [name for name, s in result.scores.items() if not s.passed]
        print(f"  {'pass' if result.passed else 'FAIL: ' + ', '.join(failed)} ({seconds:.0f} s)")
        results.append(result)

    report = render_report(
        results, prompt_version=PLAN_DRAFT.version, model=client.model, today=today
    )
    out = FAKE_REPORT if fake else REPORTS / f"plan_draft_v{PLAN_DRAFT.version}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(report.encode())
    print(f"\n{sum(r.passed for r in results)} of {len(results)} cases pass. Report: {out}")
    await get_engine().dispose()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cases", nargs="*", help="case names; default: all")
    parser.add_argument("--model", help="a Gemini model id; default: AI_MODEL")
    parser.add_argument("--record", action="store_true", help="save answers for the CI replay")
    parser.add_argument("--fake", action="store_true", help="fake answers, no key needed")
    args = parser.parse_args()
    known = {c.name for c in load_cases()}
    if unknown := set(args.cases) - known:
        parser.error(
            f"unknown case(s): {', '.join(sorted(unknown))}; known: {', '.join(sorted(known))}"
        )
    if args.record and args.fake:
        parser.error("--record needs real answers; leave out --fake")
    run = main(args.cases, model=args.model, record=args.record, fake=args.fake)
    # psycopg's async mode needs the selector loop on Windows (as in seed_dev.py).
    sys.exit(asyncio.run(run, loop_factory=asyncio.SelectorEventLoop))
