"""Events, functions and tasks: behaviour and one test per permission rule.

Builds on the `world` fixture (Decor team: owner, planner, member, pending, outsider).
"""

from datetime import UTC, datetime

from tests.conftest import SANGEET, WEDDING, Plan, World, utc

# --- events -------------------------------------------------------------------------------------


async def test_only_planners_create_events(world: World) -> None:
    url = world.team_url("/events")
    assert (
        await world.client.post(url, json=WEDDING, headers=world.owner.headers)
    ).status_code == 201
    member = await world.client.post(url, json=WEDDING, headers=world.member.headers)
    assert member.status_code == 403
    for who in (world.pending, world.outsider):
        response = await world.client.post(url, json=WEDDING, headers=who.headers)
        assert response.status_code == 404


async def test_event_input_is_validated(world: World) -> None:
    url = world.team_url("/events")
    for bad in ({"timezone": "Mars/Olympus"}, {"starts_on": "2027-02-16"}):
        response = await world.client.post(url, json=WEDDING | bad, headers=world.planner.headers)
        assert response.status_code == 422, bad


async def test_members_read_events_and_functions(world: World, plan: Plan) -> None:
    for suffix in ("", "/functions"):
        response = await world.client.get(
            f"/events/{plan.event_id}{suffix}", headers=world.member.headers
        )
        assert response.status_code == 200
    listed = await world.client.get(world.team_url("/events"), headers=world.member.headers)
    assert [e["id"] for e in listed.json()] == [plan.event_id]


async def test_outsiders_cannot_see_events(world: World, plan: Plan) -> None:
    for who in (world.pending, world.outsider):
        for url in (f"/events/{plan.event_id}", f"/events/{plan.event_id}/functions"):
            assert (await world.client.get(url, headers=who.headers)).status_code == 404


async def test_members_cannot_change_events(world: World, plan: Plan) -> None:
    url = f"/events/{plan.event_id}"
    patch = await world.client.patch(url, json={"name": "X"}, headers=world.member.headers)
    delete = await world.client.delete(url, headers=world.member.headers)
    assert patch.status_code == delete.status_code == 403


async def test_event_update_keeps_dates_in_order(world: World, plan: Plan) -> None:
    response = await world.client.patch(
        f"/events/{plan.event_id}", json={"ends_on": "2027-02-01"}, headers=world.planner.headers
    )
    assert response.status_code == 422


# --- functions and time zones -------------------------------------------------------------------


async def test_times_without_offset_are_read_in_event_timezone(world: World, plan: Plan) -> None:
    [sangeet] = (
        await world.client.get(f"/events/{plan.event_id}/functions", headers=world.member.headers)
    ).json()
    # 18:00 in Jaipur (UTC+5:30) is 12:30 UTC.
    assert utc(sangeet["start_at"]) == datetime(2027, 2, 14, 12, 30, tzinfo=UTC)


async def test_times_with_offset_are_kept_as_sent(world: World, plan: Plan) -> None:
    response = await world.client.patch(
        f"/functions/{plan.function_id}",
        json={"start_at": "2027-02-14T13:00:00Z"},
        headers=world.planner.headers,
    )
    assert utc(response.json()["start_at"]) == datetime(2027, 2, 14, 13, 0, tzinfo=UTC)


async def test_function_must_end_after_it_starts(world: World, plan: Plan) -> None:
    bad = SANGEET | {"end_at": "2027-02-14T17:00"}
    create = await world.client.post(
        f"/events/{plan.event_id}/functions", json=bad, headers=world.planner.headers
    )
    assert create.status_code == 422

    update = await world.client.patch(
        f"/functions/{plan.function_id}",
        json={"end_at": "2027-02-14T10:00"},
        headers=world.planner.headers,
    )
    assert update.status_code == 422
    # The rejected update changed nothing.
    [sangeet] = (
        await world.client.get(f"/events/{plan.event_id}/functions", headers=world.planner.headers)
    ).json()
    assert utc(sangeet["end_at"]) == datetime(2027, 2, 14, 17, 30, tzinfo=UTC)


async def test_members_cannot_change_functions(world: World, plan: Plan) -> None:
    url = f"/functions/{plan.function_id}"
    patch = await world.client.patch(url, json={"venue": "X"}, headers=world.member.headers)
    delete = await world.client.delete(url, headers=world.member.headers)
    assert patch.status_code == delete.status_code == 403


async def test_deleting_a_function_keeps_its_tasks_on_the_event(world: World, plan: Plan) -> None:
    response = await world.client.delete(
        f"/functions/{plan.function_id}", headers=world.planner.headers
    )
    assert response.status_code == 204
    task = await world.client.get(f"/tasks/{plan.member_task_id}", headers=world.planner.headers)
    assert task.status_code == 200 and task.json()["function_id"] is None


# --- tasks: creating and assigning --------------------------------------------------------------


async def test_task_defaults(world: World, plan: Plan) -> None:
    task = (
        await world.client.get(f"/tasks/{plan.member_task_id}", headers=world.planner.headers)
    ).json()
    assert task["status"] == "todo" and task["priority"] == "medium"
    assert task["completed_at"] is None
    assert utc(task["due_at"]) == datetime(2027, 2, 14, 9, 30, tzinfo=UTC)  # 15:00 IST


async def test_only_planners_create_tasks(world: World, plan: Plan) -> None:
    response = await world.client.post(
        f"/events/{plan.event_id}/tasks", json={"title": "X"}, headers=world.member.headers
    )
    assert response.status_code == 403


async def test_assignee_must_be_approved_team_member(world: World, plan: Plan) -> None:
    for who in (world.pending, world.outsider):
        response = await world.client.post(
            f"/events/{plan.event_id}/tasks",
            json={"title": "X", "assignee_id": who.id},
            headers=world.planner.headers,
        )
        assert response.status_code == 422
        response = await world.client.patch(
            f"/tasks/{plan.member_task_id}",
            json={"assignee_id": who.id},
            headers=world.planner.headers,
        )
        assert response.status_code == 422


async def test_task_function_must_belong_to_the_same_event(world: World, plan: Plan) -> None:
    other = await world.client.post(
        world.team_url("/events"), json=WEDDING | {"name": "Other"}, headers=world.planner.headers
    )
    response = await world.client.post(
        f"/events/{other.json()['id']}/tasks",
        json={"title": "X", "function_id": plan.function_id},
        headers=world.planner.headers,
    )
    assert response.status_code == 422


async def test_planner_can_unassign_but_not_blank_the_title(world: World, plan: Plan) -> None:
    url = f"/tasks/{plan.member_task_id}"
    unassign = await world.client.patch(
        url, json={"assignee_id": None}, headers=world.planner.headers
    )
    assert unassign.status_code == 200 and unassign.json()["assignee_id"] is None
    blank = await world.client.patch(url, json={"title": None}, headers=world.planner.headers)
    assert blank.status_code == 422


# --- tasks: who sees what -----------------------------------------------------------------------


async def test_members_see_only_their_own_tasks(world: World, plan: Plan) -> None:
    url = f"/events/{plan.event_id}/tasks"
    planner_view = await world.client.get(url, headers=world.planner.headers)
    member_view = await world.client.get(url, headers=world.member.headers)
    assert len(planner_view.json()) == 2
    assert [t["id"] for t in member_view.json()] == [plan.member_task_id]

    # Asking for someone else's tasks doesn't get around it.
    sneaky = await world.client.get(
        url, params={"assignee_id": world.planner.id}, headers=world.member.headers
    )
    assert sneaky.json() == []

    other = await world.client.get(f"/tasks/{plan.planner_task_id}", headers=world.member.headers)
    assert other.status_code == 404


async def test_outsiders_cannot_see_tasks(world: World, plan: Plan) -> None:
    for who in (world.pending, world.outsider):
        listed = await world.client.get(f"/events/{plan.event_id}/tasks", headers=who.headers)
        one = await world.client.get(f"/tasks/{plan.member_task_id}", headers=who.headers)
        assert listed.status_code == one.status_code == 404


async def test_task_filters(world: World, plan: Plan) -> None:
    url = f"/events/{plan.event_id}/tasks"
    by_function = await world.client.get(
        url, params={"function_id": plan.function_id}, headers=world.planner.headers
    )
    assert [t["id"] for t in by_function.json()] == [plan.member_task_id]
    done = await world.client.get(url, params={"status": "done"}, headers=world.planner.headers)
    assert done.json() == []


async def test_my_tasks(world: World, plan: Plan) -> None:
    mine = await world.client.get("/tasks/mine", headers=world.member.headers)
    assert [t["id"] for t in mine.json()] == [plan.member_task_id]
    nothing = await world.client.get("/tasks/mine", headers=world.outsider.headers)
    assert nothing.json() == []


async def test_my_tasks_carry_their_event_and_team(world: World, plan: Plan) -> None:
    """My Tasks spans events: each task says where it belongs, so the app needs no extra calls."""
    [member_task] = (await world.client.get("/tasks/mine", headers=world.member.headers)).json()
    assert member_task["event_name"] == WEDDING["name"]
    assert member_task["event_timezone"] == "Asia/Kolkata"
    assert member_task["team_id"] == world.team_id
    assert member_task["team_name"] == "Decor"
    assert member_task["function_name"] == "Sangeet"
    assert member_task["my_role"] == "member"
    assert "risk" in member_task  # still a full task

    [planner_task] = (await world.client.get("/tasks/mine", headers=world.planner.headers)).json()
    assert planner_task["function_name"] is None  # an event-wide task
    assert planner_task["my_role"] == "planner"


async def mine(world: World, who, **params) -> list[dict]:
    response = await world.client.get("/tasks/mine", params=params, headers=who.headers)
    assert response.status_code == 200, response.text
    return response.json()


async def set_status(world: World, task_id: str, status: str) -> None:
    response = await world.client.patch(
        f"/tasks/{task_id}", json={"status": status}, headers=world.member.headers
    )
    assert response.status_code == 200, response.text


async def test_my_tasks_split_open_and_done(world: World, plan: Plan) -> None:
    await set_status(world, plan.member_task_id, "done")
    assert await mine(world, world.member) == []  # open only, by default
    [done] = await mine(world, world.member, done=True)
    assert done["id"] == plan.member_task_id and done["event_name"] == WEDDING["name"]

    await set_status(world, plan.member_task_id, "in_progress")  # reopened: back to open
    assert [t["id"] for t in await mine(world, world.member)] == [plan.member_task_id]
    assert await mine(world, world.member, done=True) == []
    assert await mine(world, world.outsider, done=True) == []


async def test_my_done_tasks_page_newest_finished_first(world: World, plan: Plan) -> None:
    ids = []
    for title in ["First", "Second", "Third"]:
        response = await world.client.post(
            f"/events/{plan.event_id}/tasks",
            json={"title": title, "assignee_id": world.member.id},
            headers=world.planner.headers,
        )
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    for task_id in ids:  # finished in this order
        await set_status(world, task_id, "done")

    page = await mine(world, world.member, done=True, limit=2)
    assert [t["title"] for t in page] == ["Third", "Second"]
    rest = await mine(world, world.member, done=True, limit=2, before=page[-1]["completed_at"])
    assert [t["title"] for t in rest] == ["First"]
    assert await mine(world, world.member, done=True, before=rest[-1]["completed_at"]) == []
    # The open list doesn't page: limit is for done tasks only.
    assert [t["id"] for t in await mine(world, world.member, limit=1)] == [plan.member_task_id]


# --- tasks: updating ----------------------------------------------------------------------------


async def test_assignee_updates_status_and_completion_is_tracked(world: World, plan: Plan) -> None:
    url = f"/tasks/{plan.member_task_id}"
    done = await world.client.patch(url, json={"status": "done"}, headers=world.member.headers)
    assert done.status_code == 200 and done.json()["completed_at"] is not None

    reopened = await world.client.patch(
        url, json={"status": "in_progress"}, headers=world.member.headers
    )
    assert reopened.json()["completed_at"] is None


async def test_members_can_only_change_status(world: World, plan: Plan) -> None:
    url = f"/tasks/{plan.member_task_id}"
    for change in ({"title": "Easier task"}, {"due_at": "2027-03-01T10:00"}, {"assignee_id": None}):
        response = await world.client.patch(url, json=change, headers=world.member.headers)
        assert response.status_code == 403, change
    delete = await world.client.delete(url, headers=world.member.headers)
    assert delete.status_code == 403


# --- removal and deletion -----------------------------------------------------------------------


async def test_removed_member_tasks_become_unassigned(world: World, plan: Plan) -> None:
    response = await world.client.delete(world.member_url("member"), headers=world.planner.headers)
    assert response.status_code == 204

    task = await world.client.get(f"/tasks/{plan.member_task_id}", headers=world.planner.headers)
    assert task.json()["assignee_id"] is None
    mine = await world.client.get("/tasks/mine", headers=world.member.headers)
    assert mine.json() == []


async def test_deleting_an_event_deletes_its_functions_and_tasks(world: World, plan: Plan) -> None:
    response = await world.client.delete(f"/events/{plan.event_id}", headers=world.planner.headers)
    assert response.status_code == 204
    for url in (f"/tasks/{plan.member_task_id}", f"/events/{plan.event_id}/functions"):
        assert (await world.client.get(url, headers=world.planner.headers)).status_code == 404
