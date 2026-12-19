"""Comments, the activity log, sign-out-everywhere, and renaming/deleting workspaces and teams.

Builds on the `world` (Decor team) and `plan` (wedding with two tasks) fixtures.
"""

import httpx2

from tests.conftest import Plan, World


async def comment(world: World, who, task_id: str, body: str = "On it") -> httpx2.Response:
    return await world.client.post(
        f"/tasks/{task_id}/comments", json={"body": body}, headers=who.headers
    )


# --- comments -----------------------------------------------------------------------------------


async def test_assignee_and_planners_can_comment(world: World, plan: Plan) -> None:
    first = await comment(world, world.member, plan.member_task_id, "Stage vendor confirmed")
    second = await comment(world, world.planner, plan.member_task_id, "Great, thanks")
    assert first.status_code == second.status_code == 201
    assert first.json()["author_name"] == "Member" and first.json()["edited_at"] is None

    thread = await world.client.get(
        f"/tasks/{plan.member_task_id}/comments", headers=world.member.headers
    )
    assert [c["body"] for c in thread.json()] == ["Stage vendor confirmed", "Great, thanks"]


async def test_comments_page_newest_first_but_read_oldest_first(world: World, plan: Plan) -> None:
    for body in ["one", "two", "three", "four", "five"]:
        assert (await comment(world, world.member, plan.member_task_id, body)).status_code == 201
    url = f"/tasks/{plan.member_task_id}/comments"

    async def page(**params) -> list[dict]:
        response = await world.client.get(url, params=params, headers=world.member.headers)
        assert response.status_code == 200, response.text
        return response.json()

    newest = await page(limit=2)
    assert [c["body"] for c in newest] == ["four", "five"]  # the latest two, in reading order
    earlier = await page(limit=2, before=newest[0]["created_at"])
    assert [c["body"] for c in earlier] == ["two", "three"]  # "four" itself is not repeated
    first = await page(limit=2, before=earlier[0]["created_at"])
    assert [c["body"] for c in first] == ["one"]
    assert await page(limit=2, before=first[0]["created_at"]) == []
    assert len(await page()) == 5  # default page is 50
    bad = await world.client.get(url, params={"limit": 0}, headers=world.member.headers)
    assert bad.status_code == 422


async def test_comments_follow_task_visibility(world: World, plan: Plan) -> None:
    # A member can't read or write comments on someone else's task; outsiders on nothing.
    for who, task in [
        (world.member, plan.planner_task_id),
        (world.outsider, plan.member_task_id),
        (world.pending, plan.member_task_id),
    ]:
        assert (await comment(world, who, task)).status_code == 404
        listed = await world.client.get(f"/tasks/{task}/comments", headers=who.headers)
        assert listed.status_code == 404


async def test_empty_comment_is_rejected(world: World, plan: Plan) -> None:
    assert (await comment(world, world.member, plan.member_task_id, "   ")).status_code == 422


async def test_only_the_author_edits_a_comment(world: World, plan: Plan) -> None:
    comment_id = (await comment(world, world.member, plan.member_task_id)).json()["id"]
    url = f"/comments/{comment_id}"

    planner = await world.client.patch(url, json={"body": "X"}, headers=world.planner.headers)
    assert planner.status_code == 403

    author = await world.client.patch(url, json={"body": "Done!"}, headers=world.member.headers)
    assert author.status_code == 200
    assert author.json()["body"] == "Done!" and author.json()["edited_at"] is not None


async def test_author_or_planner_deletes_a_comment(world: World, plan: Plan) -> None:
    by_planner = (await comment(world, world.planner, plan.member_task_id)).json()["id"]
    by_member = (await comment(world, world.member, plan.member_task_id)).json()["id"]

    # The member can't delete the planner's comment...
    response = await world.client.delete(f"/comments/{by_planner}", headers=world.member.headers)
    assert response.status_code == 403
    # ...but can delete their own, and a planner can delete anyone's (moderation).
    for comment_id, who in [(by_member, world.member), (by_planner, world.owner)]:
        response = await world.client.delete(f"/comments/{comment_id}", headers=who.headers)
        assert response.status_code == 204


async def test_outsider_cannot_touch_a_comment(world: World, plan: Plan) -> None:
    comment_id = (await comment(world, world.member, plan.member_task_id)).json()["id"]
    url = f"/comments/{comment_id}"
    patch = await world.client.patch(url, json={"body": "X"}, headers=world.outsider.headers)
    delete = await world.client.delete(url, headers=world.outsider.headers)
    assert patch.status_code == delete.status_code == 404


# --- activity log -------------------------------------------------------------------------------


async def actions(world: World, url: str, who=None) -> list[str]:
    response = await world.client.get(url, headers=(who or world.planner).headers)
    assert response.status_code == 200, response.text
    return [entry["action"] for entry in response.json()]


async def test_changes_are_logged_newest_first(world: World, plan: Plan) -> None:
    await world.client.patch(
        f"/tasks/{plan.member_task_id}", json={"status": "done"}, headers=world.member.headers
    )
    await comment(world, world.member, plan.member_task_id)

    history = await actions(world, f"/tasks/{plan.member_task_id}/activity")
    assert history == ["comment.added", "task.status_changed", "task.created"]


async def test_status_change_entry_has_details_and_actor(world: World, plan: Plan) -> None:
    await world.client.patch(
        f"/tasks/{plan.member_task_id}",
        json={"status": "in_progress"},
        headers=world.member.headers,
    )
    response = await world.client.get(
        f"/tasks/{plan.member_task_id}/activity", headers=world.planner.headers
    )
    latest = response.json()[0]
    assert latest["action"] == "task.status_changed"
    assert latest["details"] == {"from": "todo", "to": "in_progress"}
    assert latest["actor_name"] == "Member"


async def test_task_edits_are_split_into_meaningful_entries(world: World, plan: Plan) -> None:
    await world.client.patch(
        f"/tasks/{plan.member_task_id}",
        json={"assignee_id": world.planner.id, "priority": "urgent", "title": "Stage + lights"},
        headers=world.planner.headers,
    )
    response = await world.client.get(
        f"/tasks/{plan.member_task_id}/activity", headers=world.planner.headers
    )
    by_action = {e["action"]: e["details"] for e in response.json()}
    assert by_action["task.assigned"] == {"from": world.member.id, "to": world.planner.id}
    assert set(by_action["task.updated"]["changes"]) == {"priority", "title"}


async def test_unchanged_values_are_not_logged(world: World, plan: Plan) -> None:
    before = await actions(world, f"/tasks/{plan.member_task_id}/activity")
    await world.client.patch(
        f"/tasks/{plan.member_task_id}", json={"status": "todo"}, headers=world.member.headers
    )
    assert await actions(world, f"/tasks/{plan.member_task_id}/activity") == before


async def test_team_activity_is_for_planners_only(world: World, plan: Plan) -> None:
    team_log = await actions(world, world.team_url("/activity"))
    # The fixture's setup is all there, oldest last.
    assert team_log[-1] == "team.created"
    assert {"member.join_requested", "member.approved", "member.role_changed"} <= set(team_log)
    assert {"event.created", "function.created", "task.created"} <= set(team_log)

    member = await world.client.get(world.team_url("/activity"), headers=world.member.headers)
    assert member.status_code == 403
    outsider = await world.client.get(world.team_url("/activity"), headers=world.outsider.headers)
    assert outsider.status_code == 404


async def test_members_see_event_activity_only_for_their_tasks(world: World, plan: Plan) -> None:
    response = await world.client.get(
        f"/events/{plan.event_id}/activity", headers=world.member.headers
    )
    assert response.status_code == 200
    assert {e["task_id"] for e in response.json()} == {plan.member_task_id}

    other = await world.client.get(
        f"/tasks/{plan.planner_task_id}/activity", headers=world.member.headers
    )
    assert other.status_code == 404


async def test_history_survives_deleting_the_task(world: World, plan: Plan) -> None:
    await world.client.delete(f"/tasks/{plan.planner_task_id}", headers=world.planner.headers)
    response = await world.client.get(
        f"/events/{plan.event_id}/activity", headers=world.planner.headers
    )
    entries = [e for e in response.json() if e["task_id"] == plan.planner_task_id]
    assert [e["action"] for e in entries] == ["task.deleted", "task.created"]
    assert entries[0]["details"]["title"] == "Book hotel block"


async def test_history_survives_deleting_the_event(world: World, plan: Plan) -> None:
    await world.client.delete(f"/events/{plan.event_id}", headers=world.planner.headers)
    response = await world.client.get(world.team_url("/activity"), headers=world.planner.headers)
    latest = response.json()[0]
    assert latest["action"] == "event.deleted"
    assert latest["details"] == {"deleted_event_id": plan.event_id, "name": "Rao-Mehta Wedding"}


async def test_activity_paging(world: World, plan: Plan) -> None:
    url = world.team_url("/activity")
    everything = (await world.client.get(url, headers=world.planner.headers)).json()
    first = (await world.client.get(url, params={"limit": 3}, headers=world.planner.headers)).json()
    rest = (
        await world.client.get(
            url, params={"before": first[-1]["created_at"]}, headers=world.planner.headers
        )
    ).json()
    assert [e["id"] for e in first + rest] == [e["id"] for e in everything]


async def test_member_removal_is_logged(world: World, plan: Plan) -> None:
    await world.client.delete(world.member_url("pending"), headers=world.planner.headers)
    await world.client.delete(world.member_url("member"), headers=world.member.headers)
    log = await actions(world, world.team_url("/activity"))
    assert log[:2] == ["member.left", "member.request_rejected"]


# --- sign out everywhere ------------------------------------------------------------------------


async def test_logout_all_revokes_every_session(client: httpx2.AsyncClient) -> None:
    creds = {"email": "asha@example.com", "password": "correct horse battery"}
    await client.post("/auth/register", json=creds | {"full_name": "Asha"})
    laptop = (await client.post("/auth/login", json=creds)).json()
    phone = (await client.post("/auth/login", json=creds)).json()

    response = await client.post(
        "/auth/logout-all", headers={"Authorization": f"Bearer {laptop['access_token']}"}
    )
    assert response.status_code == 204
    for session in (laptop, phone):
        refreshed = await client.post(
            "/auth/refresh", json={"refresh_token": session["refresh_token"]}
        )
        assert refreshed.status_code == 401


# --- rename and delete --------------------------------------------------------------------------


async def test_only_owner_renames_or_deletes_workspace(world: World) -> None:
    url = f"/workspaces/{world.workspace_id}"
    for who in (world.planner, world.member):
        assert (
            await world.client.patch(url, json={"name": "X"}, headers=who.headers)
        ).status_code == 403
        assert (await world.client.delete(url, headers=who.headers)).status_code == 403
    assert (
        await world.client.patch(url, json={"name": "X"}, headers=world.outsider.headers)
    ).status_code == 404

    renamed = await world.client.patch(url, json={"name": "Rao & Co"}, headers=world.owner.headers)
    assert renamed.json()["name"] == "Rao & Co"


async def test_deleting_workspace_deletes_everything(world: World, plan: Plan) -> None:
    response = await world.client.delete(
        f"/workspaces/{world.workspace_id}", headers=world.owner.headers
    )
    assert response.status_code == 204
    for url in (world.team_url(), f"/events/{plan.event_id}", f"/tasks/{plan.member_task_id}"):
        assert (await world.client.get(url, headers=world.owner.headers)).status_code == 404
    assert (await world.client.get("/tasks/mine", headers=world.member.headers)).json() == []


async def test_only_owner_renames_or_deletes_team(world: World) -> None:
    for who in (world.planner, world.member):
        rename = await world.client.patch(world.team_url(), json={"name": "X"}, headers=who.headers)
        delete = await world.client.delete(world.team_url(), headers=who.headers)
        assert rename.status_code == delete.status_code == 403

    renamed = await world.client.patch(
        world.team_url(), json={"name": "Decor & Florals"}, headers=world.owner.headers
    )
    assert renamed.json()["name"] == "Decor & Florals"
    assert (await actions(world, world.team_url("/activity")))[0] == "team.renamed"

    deleted = await world.client.delete(world.team_url(), headers=world.owner.headers)
    assert deleted.status_code == 204
    assert (
        await world.client.get(world.team_url(), headers=world.owner.headers)
    ).status_code == 404


async def test_team_rename_must_stay_unique(world: World) -> None:
    await world.client.post(
        f"/workspaces/{world.workspace_id}/teams",
        json={"name": "Food"},
        headers=world.owner.headers,
    )
    response = await world.client.patch(
        world.team_url(), json={"name": "Food"}, headers=world.owner.headers
    )
    assert response.status_code == 409
