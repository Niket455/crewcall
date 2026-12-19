"""The public demo: signing in with one tap, what visitors may change, and the rebuild."""

import uuid
from datetime import timedelta

import httpx2
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import rate_limit
from app.config import get_settings
from app.demo import demo_email
from app.dev_seed import WEDDING_PEOPLE
from app.main import app
from app.models import Event, RefreshToken, Task, TeamMember, User, Workspace
from app.security import create_access_token, hash_refresh_token
from app.services import demo, workspaces
from app.services.dashboard import team_dashboard
from tests.conftest import AuthedUser, World, join_with_code, utc

NOW = utc("2027-03-10T06:30:00Z")

# Everything a demo visitor may change. Adding to it is a decision, not a side effect.
ALLOWED = {
    ("POST", "/events/{event_id}/tasks"),
    ("PATCH", "/tasks/{task_id}"),
    ("POST", "/tasks/{task_id}/comments"),
    ("PATCH", "/comments/{comment_id}"),
    ("POST", "/notifications/read-all"),
    ("POST", "/notifications/{notification_id}/read"),
    # AI: the demo may draft a plan and add it (30 model calls a day for all visitors together)
    ("POST", "/events/{event_id}/plan-drafts"),
    ("POST", "/events/{event_id}/plan-drafts/{job_id}/apply"),
}
# These don't act as a signed-in user, so the rule doesn't apply to them.
NO_USER = {"/auth/register", "/auth/login", "/auth/demo", "/auth/refresh", "/auth/logout"}


def write_routes() -> list[tuple[str, str]]:
    """From the API's own description, so a new endpoint is in here by itself."""
    return [
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
        if method != "get" and path not in NO_USER and not path.startswith("/internal/")
    ]


async def demo_user(session: AsyncSession, key: str) -> AuthedUser:
    """One of the demo people, without the (slower) demo wedding."""
    user = User(email=demo_email(key), password_hash="none", full_name=WEDDING_PEOPLE[key])
    session.add(user)
    await session.flush()
    return AuthedUser(user, {"Authorization": f"Bearer {create_access_token(user.id)}"})


def web(ip: str) -> dict[str, str]:
    return {"X-Web-Secret": get_settings().web_proxy_secret, "X-Visitor-IP": ip}


async def tap(client: httpx2.AsyncClient, role: str = "planner", ip: str = "203.0.113.1"):
    return await client.post("/auth/demo", json={"role": role}, headers=web(ip))


# --- what visitors may change -------------------------------------------------------------------


@pytest.mark.parametrize(("method", "path"), write_routes())
async def test_every_change_is_refused_unless_allowed(
    client, db_session, method: str, path: str
) -> None:
    visitor = await demo_user(db_session, "arjun")
    url = path
    while "{" in url:
        url = url[: url.index("{")] + str(uuid.uuid4()) + url[url.index("}") + 1 :]
    response = await client.request(method, url, headers=visitor.headers)
    refused = response.status_code == 403 and "The demo can't do this" in response.text
    assert refused == ((method, path) not in ALLOWED), response.text


def test_the_allowed_list_names_real_endpoints() -> None:
    assert set(write_routes()) >= ALLOWED


async def test_demo_planner_works_on_tasks_but_not_on_the_team(client, db_session) -> None:
    await demo.rebuild(db_session, NOW)
    h = {"Authorization": f"Bearer {(await tap(client)).json()['access_token']}"}
    me = (await client.get("/auth/me", headers=h)).json()
    assert (me["full_name"], me["is_demo"]) == ("Arjun Mehta", True)

    [team] = (await client.get("/teams", headers=h)).json()
    team_url = f"/teams/{team['team_id']}"
    [event] = (await client.get(f"{team_url}/events", headers=h)).json()
    event_url = f"/events/{event['id']}"

    created = await client.post(f"{event_url}/tasks", json={"title": "Buy tape"}, headers=h)
    assert created.status_code == 201
    task_url = f"/tasks/{created.json()['id']}"
    edited = await client.patch(task_url, json={"title": "Buy rope", "status": "done"}, headers=h)
    assert (edited.json()["title"], edited.json()["status"]) == ("Buy rope", "done")
    comment = await client.post(f"{task_url}/comments", json={"body": "Got it"}, headers=h)
    assert comment.status_code == 201

    for method, url in [
        ("DELETE", task_url),
        ("DELETE", event_url),
        ("DELETE", f"/comments/{comment.json()['id']}"),
        ("POST", f"{team_url}/join-code"),
        ("POST", "/auth/logout-all"),
    ]:
        assert (await client.request(method, url, headers=h)).status_code == 403, url


async def test_changes_are_limited_for_all_visitors_together(
    client, db_session, monkeypatch
) -> None:
    monkeypatch.setattr(rate_limit.demo_changes, "limit", 2)
    planner = await demo_user(db_session, "arjun")
    helper = await demo_user(db_session, "mohan")
    read_all = "/notifications/read-all"
    assert (await client.post(read_all, headers=planner.headers)).status_code == 200
    assert (await client.post("/auth/logout-all", headers=planner.headers)).status_code == 403
    assert (await client.post(read_all, headers=helper.headers)).status_code == 200
    assert (await client.post(read_all, headers=helper.headers)).status_code == 429
    # Looking around still works.
    assert (await client.get("/notifications", headers=helper.headers)).status_code == 200


async def test_real_accounts_are_not_demo_accounts(world: World) -> None:
    me = (await world.client.get("/auth/me", headers=world.owner.headers)).json()
    assert me["is_demo"] is False
    renamed = await world.client.patch(
        world.team_url(), json={"name": "Flowers"}, headers=world.owner.headers
    )
    assert renamed.status_code == 200


# --- signing in ---------------------------------------------------------------------------------


async def test_the_button_says_so_when_there_is_no_demo(client) -> None:
    response = await tap(client)
    assert response.status_code == 404
    assert "isn't ready" in response.json()["detail"]


async def test_taps_are_limited_per_visitor(client, db_session, monkeypatch) -> None:
    monkeypatch.setattr(rate_limit.demo_sign_ins, "limit", 2)
    await demo_user(db_session, "arjun")
    await demo_user(db_session, "mohan")
    assert (await tap(client, "planner")).status_code == 200
    assert (await tap(client, "helper")).status_code == 200
    assert (await tap(client, "helper")).status_code == 429
    assert (await tap(client, "helper", ip="203.0.113.2")).status_code == 200


async def test_only_the_two_demo_roles_exist(client) -> None:
    assert (await tap(client, "owner")).status_code == 422


@pytest.mark.parametrize("email", ["arjun@demo.example.com", "New@DEMO.example.com"])
async def test_nobody_can_sign_up_as_a_demo_person(client, db_session, email: str) -> None:
    body = {"email": email, "password": "long enough", "full_name": "Not Arjun"}
    assert (await client.post("/auth/register", json=body)).status_code == 422
    assert await db_session.scalar(select(func.count(User.id))) == 0


async def test_strangers_cannot_ask_to_join_the_demo_team(world: World, db_session) -> None:
    c = world.client
    owner = await demo_user(db_session, "priya")
    # The route is closed to the demo, so build the team the way the rebuild does.
    workspace = await workspaces.create_workspace(db_session, owner.user, "Demo")
    access = await workspaces.create_team(db_session, owner.user, workspace.id, "Crew")
    code = {"join_code": access.team.join_code}
    refused = await c.post("/teams/join", json=code, headers=world.outsider.headers)
    assert refused.status_code == 404
    await join_with_code(c, world.outsider, world.join_code)  # other teams are unaffected


# --- the rebuild --------------------------------------------------------------------------------


async def test_rebuild_needs_the_secret(client) -> None:
    assert (await client.post("/internal/demo/rebuild")).status_code == 401


async def test_rebuild_replaces_the_wedding_and_keeps_people_signed_in(
    world: World, client, db_session
) -> None:
    secret = {"X-Internal-Secret": get_settings().internal_secret}
    first = await client.post("/internal/demo/rebuild", headers=secret)
    assert first.status_code == 200, first.text
    assert first.json()["skipped"] is False and first.json()["tasks"] > 100
    pair = (await tap(client)).json()
    h = {"Authorization": f"Bearer {pair['access_token']}"}
    old_team = (await client.get("/teams", headers=h)).json()[0]["team_id"]
    stale = (await tap(client, "helper")).json()["refresh_token"]
    await db_session.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(stale))
        .values(created_at=func.now() - timedelta(days=2))
    )

    later = NOW + timedelta(days=30)
    # Not `later` for the sessions' sake: they are compared with the real clock.
    assert await demo.rebuild(db_session) is not None

    teams = (await client.get("/teams", headers=h)).json()
    assert len(teams) == 1 and teams[0]["team_id"] != old_team
    assert (await client.get(f"/teams/{old_team}", headers=h)).status_code == 404
    refresh = await client.post("/auth/refresh", json={"refresh_token": pair["refresh_token"]})
    assert refresh.status_code == 200
    gone = await client.post("/auth/refresh", json={"refresh_token": stale})
    assert gone.status_code == 401

    # Exactly one demo world, whose dates move with the clock, and nobody else's data touched.
    await demo.rebuild(db_session, later)
    assert await db_session.scalar(select(func.count(Event.id))) == 1
    event = await db_session.scalar(select(Event))
    assert event.starts_on == (later - timedelta(days=1)).date()
    assert await db_session.scalar(select(func.count(Workspace.id))) == 2
    demo_people = User.email.like("%@demo.example.com")
    assert await db_session.scalar(select(func.count(User.id)).where(demo_people)) == len(
        WEDDING_PEOPLE
    )
    assert await db_session.get(User, world.owner.user.id) is not None


async def test_both_people_have_something_to_see(db_session) -> None:
    await demo.rebuild(db_session, NOW)
    arjun = await db_session.scalar(select(User).where(User.email == demo_email("arjun")))
    mohan = await db_session.scalar(select(User).where(User.email == demo_email("mohan")))
    team_id = await db_session.scalar(
        select(TeamMember.team_id).where(TeamMember.user_id == arjun.id)
    )
    board = await team_dashboard(db_session, arjun, team_id, NOW)
    assert {i.reason for i in board.needs_attention} == {
        "late",
        "stuck",
        "at_risk",
        "not_given_out",
    }
    assert (
        await db_session.scalar(select(func.count(Task.id)).where(Task.assignee_id == mohan.id))
        > 10
    )


async def test_a_rebuild_that_fails_leaves_the_old_demo(db_session, monkeypatch) -> None:
    await demo.rebuild(db_session, NOW)
    before = set(await db_session.scalars(select(Task.id)))

    async def broken(self) -> None:
        raise RuntimeError("halfway")

    monkeypatch.setattr(demo.Seeder, "comments", broken)
    savepoint = await db_session.begin_nested()
    with pytest.raises(RuntimeError, match="halfway"):
        await demo.rebuild(db_session, NOW)
    await savepoint.rollback()  # what closing the request's session does
    assert set(await db_session.scalars(select(Task.id))) == before


async def test_the_rebuild_is_announced_once(db_session, monkeypatch) -> None:
    sent: list[str] = []

    async def record(_session, payload: str) -> None:
        sent.append(payload)

    monkeypatch.setattr("app.realtime.publish._notify", record)
    await demo.rebuild(db_session, NOW)
    assert len(sent) == 1
    people = await db_session.scalars(select(User.id))
    assert all(str(user_id) in sent[0] for user_id in people)
