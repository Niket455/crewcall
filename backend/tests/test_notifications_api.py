"""Phase 2: reading and marking notifications, and who may see them."""

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.scan import run_scan
from tests.conftest import Plan, World, utc

DUE = utc("2027-02-14T09:30:00Z")  # the member task's deadline (15:00 in Jaipur)
H = timedelta(hours=1)


async def get(world: World, who, url: str = "/notifications", **params):
    return await world.client.get(url, params=params, headers=who.headers)


async def unread(world: World, who) -> int:
    response = await get(world, who, "/notifications/unread-count")
    assert response.status_code == 200, response.text
    return response.json()["unread"]


async def test_message_shows_the_deadline_in_the_event_timezone(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await run_scan(db_session, DUE - H)
    [n] = (await get(world, world.member)).json()
    assert n["message"] == "Due within 2 hours: Set up Sangeet stage (Sun 14 Feb, 15:00 IST)"
    assert n["task_id"] == plan.member_task_id and n["event_name"] == "Rao-Mehta Wedding"
    assert n["event_timezone"] == "Asia/Kolkata"
    assert n["read_at"] is None

    await run_scan(db_session, DUE + H)
    newest = (await get(world, world.member)).json()[0]
    assert newest["message"] == "Overdue: Set up Sangeet stage (was due Sun 14 Feb, 15:00 IST)"


async def test_mark_one_read(world: World, plan: Plan, db_session: AsyncSession) -> None:
    await run_scan(db_session, DUE - H)
    await run_scan(db_session, DUE + H)
    assert await unread(world, world.member) == 2

    newest = (await get(world, world.member)).json()[0]
    url = f"/notifications/{newest['id']}/read"
    first = await world.client.post(url, headers=world.member.headers)
    assert first.status_code == 200 and first.json()["read_at"] is not None
    assert await unread(world, world.member) == 1

    again = await world.client.post(url, headers=world.member.headers)  # idempotent
    assert again.json()["read_at"] == first.json()["read_at"]

    left = (await get(world, world.member, unread="true")).json()
    assert [n["kind"] for n in left] == ["due_2h"]


async def test_mark_all_read(world: World, plan: Plan, db_session: AsyncSession) -> None:
    await run_scan(db_session, DUE - H)
    await run_scan(db_session, DUE + H)
    response = await world.client.post("/notifications/read-all", headers=world.member.headers)
    assert response.json() == {"marked_read": 2}
    assert await unread(world, world.member) == 0
    assert await unread(world, world.planner) == 1  # other people's inboxes are untouched


async def test_paging_with_before(world: World, plan: Plan, db_session: AsyncSession) -> None:
    for offset in (-20 * H, -H, H):
        await run_scan(db_session, DUE + offset)
    first = (await get(world, world.member, limit=2)).json()
    assert [n["kind"] for n in first] == ["overdue", "due_2h"]
    rest = (await get(world, world.member, limit=2, before=first[-1]["created_at"])).json()
    assert [n["kind"] for n in rest] == ["due_24h"]


async def test_someone_elses_notification_is_404(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await run_scan(db_session, DUE - H)
    [n] = (await get(world, world.member)).json()
    for who in (world.planner, world.owner, world.outsider):
        response = await world.client.post(f"/notifications/{n['id']}/read", headers=who.headers)
        assert response.status_code == 404


async def test_notifications_need_a_login(world: World) -> None:
    assert (await world.client.get("/notifications")).status_code == 401
    assert (await world.client.post("/notifications/read-all")).status_code == 401


async def test_removed_member_no_longer_sees_old_notifications(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await run_scan(db_session, DUE - H)
    response = await world.client.delete(world.member_url("member"), headers=world.owner.headers)
    assert response.status_code == 204
    assert (await get(world, world.member)).json() == []
    assert await unread(world, world.member) == 0


async def test_reassigned_task_hides_the_old_assignees_reminders(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await run_scan(db_session, DUE - H)
    response = await world.client.patch(
        f"/tasks/{plan.member_task_id}",
        json={"assignee_id": world.planner.id},
        headers=world.planner.headers,
    )
    assert response.status_code == 200
    assert (await get(world, world.member)).json() == []


async def test_demoted_planner_no_longer_sees_overdue_for_others_tasks(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    await run_scan(db_session, DUE + H)
    assert await unread(world, world.planner) == 1
    response = await world.client.patch(
        world.member_url("planner"), json={"role": "member"}, headers=world.owner.headers
    )
    assert response.status_code == 200
    assert await unread(world, world.planner) == 0


async def test_planning_another_team_does_not_keep_overdue_for_this_one(
    world: World, plan: Plan, db_session: AsyncSession
) -> None:
    """Visibility is per team: planner rights in one team don't show another team's alerts."""
    c = world.client
    ws = await c.post("/workspaces", json={"name": "Own Co"}, headers=world.planner.headers)
    team = await c.post(
        f"/workspaces/{ws.json()['id']}/teams",
        json={"name": "Lights"},
        headers=world.planner.headers,
    )
    assert team.status_code == 201, team.text  # now a planner (owner) of Lights too

    await run_scan(db_session, DUE + H)
    assert await unread(world, world.planner) == 1  # the member's late task in Decor
    response = await c.patch(
        world.member_url("planner"), json={"role": "member"}, headers=world.owner.headers
    )
    assert response.status_code == 200
    assert await unread(world, world.planner) == 0
    assert (await get(world, world.planner)).json() == []


async def test_no_teams_means_no_alerts(world: World, plan: Plan, db_session: AsyncSession) -> None:
    await run_scan(db_session, DUE + H)
    assert (await get(world, world.outsider)).json() == []
    assert await unread(world, world.outsider) == 0
