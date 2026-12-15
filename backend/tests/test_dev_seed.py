"""The dev/demo seed (app/dev_seed.py, scripts/seed_dev.py).

Seeds at a fixed moment: noon in Jaipur on the wedding's second day (it started "yesterday").
"""

import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import dev_seed
from app.config import Settings
from app.models import ActivityLog, Event, MemberStatus, Task, TeamMember, User, Workspace
from app.services.dashboard import team_dashboard
from tests.conftest import World, utc

NOW = utc("2027-03-10T06:30:00Z")  # 12:00 in Jaipur
PASSWORD = "seed-password-for-tests"
WEDDING_TASKS = (
    sum(len(f[5]) for f in dev_seed.WEDDING_FUNCTIONS)
    + len(dev_seed.WEDDING_EARLY_TASKS)
    + len(dev_seed.WEDDING_NOW_TASKS)
)


async def seed_users(session: AsyncSession) -> int:
    return await session.scalar(
        select(func.count(User.id)).where(User.email.like("%@seed.example.com"))
    )


async def test_seed_builds_a_wedding_with_every_dashboard_state(db_session: AsyncSession):
    result = await dev_seed.seed(db_session, PASSWORD, NOW)

    assert len(result.users) == len(dev_seed.PEOPLE) == 11
    assert (result.events, result.functions) == (2, 9)
    assert result.tasks == WEDDING_TASKS + len(dev_seed.DINNER_TASKS) >= 115

    wedding = await db_session.scalar(select(Event).where(Event.name == "Sharma–Kapoor Wedding"))
    assert (str(wedding.starts_on), str(wedding.ends_on)) == ("2027-03-09", "2027-03-12")

    arjun = await db_session.scalar(select(User).where(User.email == "arjun@seed.example.com"))
    board = await team_dashboard(db_session, arjun, wedding.team_id, NOW)
    [summary] = board.events
    assert summary.total == WEDDING_TASKS
    assert 0 < summary.done < summary.total
    assert summary.late >= 2 and summary.at_risk >= 2 and summary.stuck >= 2
    assert summary.not_given_out >= 5
    assert {item.reason for item in board.needs_attention} == {
        "late",
        "stuck",
        "at_risk",
        "not_given_out",
    }

    # Neha is still waiting; Mohan helps on both teams.
    neha_status = await db_session.scalar(
        select(TeamMember.status)
        .join(User, User.id == TeamMember.user_id)
        .where(User.email == "neha@seed.example.com")
    )
    assert neha_status == MemberStatus.PENDING
    mohan_teams = await db_session.scalar(
        select(func.count())
        .select_from(TeamMember)
        .join(User, User.id == TeamMember.user_id)
        .where(User.email == "mohan@seed.example.com")
    )
    assert mohan_teams == 2

    # Helpers marked their own tasks done, so the history reads "Mohan marked it Done".
    mohan = await db_session.scalar(select(User).where(User.email == "mohan@seed.example.com"))
    assert await db_session.scalar(
        select(func.count(ActivityLog.id)).where(
            ActivityLog.actor_id == mohan.id, ActivityLog.action == "task.status_changed"
        )
    )


async def test_reset_removes_only_seed_data(world: World, db_session: AsyncSession):
    await dev_seed.seed(db_session, PASSWORD, NOW)
    assert await dev_seed.already_seeded(db_session)

    assert await dev_seed.reset(db_session) == 11
    assert await seed_users(db_session) == 0
    assert not await dev_seed.already_seeded(db_session)
    assert (
        await db_session.scalar(select(Workspace.id).where(Workspace.name == "Sharma Weddings"))
        is None
    )
    # The world fixture's own team and users are untouched.
    assert await db_session.scalar(select(Workspace.id).where(Workspace.name == "Rao Weddings"))
    assert await db_session.get(User, world.owner.user.id) is not None

    # And it can be built again from scratch.
    result = await dev_seed.seed(db_session, PASSWORD, NOW)
    assert await db_session.scalar(select(func.count(Task.id))) >= result.tasks


def load_cli():
    path = Path(__file__).resolve().parents[1] / "scripts" / "seed_dev.py"
    spec = importlib.util.spec_from_file_location("seed_dev_cli", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cli_refuses_production(monkeypatch: pytest.MonkeyPatch):
    cli = load_cli()
    prod = Settings(
        app_env="prod",
        jwt_secret="x" * 40,
        internal_secret="y" * 40,
        web_proxy_secret="z" * 40,
        database_url="postgresql://u:p@db.example.com:5432/postgres",
        seed_password=PASSWORD,
    )
    monkeypatch.setattr(cli, "get_settings", lambda: prod)
    monkeypatch.setattr("sys.argv", ["seed_dev.py"])
    with pytest.raises(SystemExit, match="production"):
        cli.main()


def test_cli_needs_a_seed_password(monkeypatch: pytest.MonkeyPatch):
    cli = load_cli()
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(app_env="dev", seed_password=""))
    monkeypatch.setattr("sys.argv", ["seed_dev.py"])
    with pytest.raises(SystemExit, match="SEED_PASSWORD"):
        cli.main()
