"""The public demo: one shared wedding that anyone can try without signing up.

pg_cron rebuilds it every 6 hours (POST /internal/demo/rebuild): its dates are relative to "now",
so it would go stale, and visitors leave their changes behind.
"""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.demo import demo_email
from app.dev_seed import WEDDING_PEOPLE, WORKSPACE, Seeder, SeedResult
from app.errors import NotFoundError
from app.models import RefreshToken, User, Workspace
from app.realtime.publish import SILENT
from app.schemas.auth import TokenPair
from app.security import hash_password
from app.services import announce, auth, workspaces

DemoRole = Literal["planner", "helper"]

# The planner is a co-planner, not the workspace owner: renaming teams and changing roles are out
# of reach by the normal rules already.
PERSONAS: dict[DemoRole, str] = {"planner": "arjun", "helper": "mohan"}

# Any fixed number, unique to this job (see SCAN_LOCK_ID in scan.py).
REBUILD_LOCK_ID = 2_000_000_002
# Whoever hasn't used the demo for this long has to tap the button again.
KEEP_SESSIONS = timedelta(days=1)


async def sign_in(session: AsyncSession, role: DemoRole) -> TokenPair:
    """A normal session for one of the demo people. No password involved."""
    user = await session.scalar(select(User).where(User.email == demo_email(PERSONAS[role])))
    if user is None:
        raise NotFoundError("The demo isn't ready yet. Please try again later.")
    return await auth.issue_tokens(session, user)


async def rebuild(session: AsyncSession, now: datetime | None = None) -> SeedResult | None:
    """Replace the demo wedding with a fresh one. None if another rebuild is running.

    All in one transaction: visitors keep the old wedding until the new one is complete, and a
    failure halfway leaves the old one in place. The new one is built before the old one is
    deleted, so that a visitor saving a change waits for the short delete, not the whole build.
    The people are kept, so nobody is signed out.
    """
    if not await session.scalar(select(func.pg_try_advisory_xact_lock(REBUILD_LOCK_ID))):
        return None
    now = now or datetime.now(UTC)

    # The services commit after every step. On this second session, which shares our connection,
    # that only ends a savepoint; the real commit is ours, at the end.
    connection = await session.connection()
    async with AsyncSession(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    ) as build:
        build.info[SILENT] = True  # hundreds of steps; we announce the result once
        people = await _people(build)
        owner = people["priya"]
        old = await build.scalars(select(Workspace.id).where(Workspace.owner_id == owner.id))
        old_ids = old.all()

        seeder = Seeder(build, now, people)
        workspace = await workspaces.create_workspace(build, owner, WORKSPACE)
        await seeder.wedding_team(workspace.id)
        await seeder.comments()
        for workspace_id in old_ids:
            await workspaces.delete_workspace(build, owner, workspace_id)
        await build.execute(
            delete(RefreshToken).where(
                RefreshToken.user_id.in_([user.id for user in people.values()]),
                RefreshToken.created_at < now - KEEP_SESSIONS,
            )
        )
        await build.commit()

    await announce.workspace_changed(session, workspace)
    await session.commit()
    return seeder.result


async def _people(session: AsyncSession) -> dict[str, User]:
    """The demo people by key, created the first time."""
    emails = {demo_email(key): key for key in WEDDING_PEOPLE}
    found = await session.scalars(select(User).where(User.email.in_(emails)))
    people = {emails[user.email]: user for user in found}
    missing = {key: name for key, name in WEDDING_PEOPLE.items() if key not in people}
    if missing:
        # A random password that nobody ever sees: the only way in is the button.
        password_hash = await auth.in_password_worker(hash_password, secrets.token_urlsafe(32))
        for key, name in missing.items():
            people[key] = User(email=demo_email(key), full_name=name, password_hash=password_hash)
        session.add_all(people[key] for key in missing)
        await session.flush()
    return people
