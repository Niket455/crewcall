"""Fill the local database with a realistic wedding to click around in (see app/dev_seed.py).

Run from backend/ with the database up:
    python scripts/seed_dev.py           # create it (refuses if it already exists)
    python scripts/seed_dev.py --reset   # delete the seed data and build it again

Accounts are <name>@seed.example.com with the password from SEED_PASSWORD in .env (8+
characters; no password lives in the repo). Only seed users and the workspaces they own are
ever deleted: your own accounts and events are not touched. Refuses to run in production.
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports from backend/

from app import dev_seed  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import get_engine, get_sessionmaker  # noqa: E402


async def run(reset: bool, password: str) -> None:
    async with get_sessionmaker()() as session:
        if await dev_seed.already_seeded(session):
            if not reset:
                sys.exit("Seed data already exists. Run with --reset to rebuild it.")
            print(f"Removed {await dev_seed.reset(session)} seed users and their workspaces.")
        result = await dev_seed.seed(session, password)
    await get_engine().dispose()

    print(
        f"Seeded {result.events} events, {result.functions} functions, {result.tasks} tasks "
        f"in '{dev_seed.WORKSPACE}'. Password for every account: SEED_PASSWORD from .env."
    )
    print("Try:")
    print(f"  owner (both teams)        {result.users['priya']}")
    print(f"  co-planner, Wedding Crew  {result.users['arjun']}")
    print(f"  helper on both teams      {result.users['mohan']}")
    print(f"  waiting to join           {result.users['neha']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="delete the seed data first")
    args = parser.parse_args()

    settings = get_settings()
    if settings.app_env == "prod":
        sys.exit("Refusing to seed a production database.")
    if len(settings.seed_password) < 8:
        sys.exit("Set SEED_PASSWORD (8+ characters) in .env first.")
    # psycopg async needs the selector event loop (Windows defaults to the proactor loop).
    asyncio.run(run(args.reset, settings.seed_password), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    main()
