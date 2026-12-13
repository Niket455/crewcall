"""Permission tests for workspaces and teams: one test per rule.

Every test starts from the same team ("Decor") with five kinds of people:
owner (workspace owner), planner (co-planner), member, pending (join request not yet approved)
and outsider (no relation to the workspace).
"""

from tests.conftest import World, join_with_code

# --- workspaces ---------------------------------------------------------------------------------


async def test_workspace_visible_to_owner_and_approved_members_only(world: World) -> None:
    for who in (world.owner, world.planner, world.member):
        listed = await world.client.get("/workspaces", headers=who.headers)
        assert [w["id"] for w in listed.json()] == [world.workspace_id]
        one = await world.client.get(f"/workspaces/{world.workspace_id}", headers=who.headers)
        assert one.status_code == 200

    for who in (world.pending, world.outsider):
        listed = await world.client.get("/workspaces", headers=who.headers)
        assert listed.json() == []
        one = await world.client.get(f"/workspaces/{world.workspace_id}", headers=who.headers)
        assert one.status_code == 404


async def test_everything_requires_login(world: World) -> None:
    for method, url in [
        ("GET", "/workspaces"),
        ("POST", "/workspaces"),
        ("GET", "/teams"),
        ("GET", world.team_url()),
        ("GET", world.team_url("/members")),
    ]:
        response = await world.client.request(method, url)
        assert response.status_code == 401, (method, url)


# --- teams ----------------------------------------------------------------------------------------


async def test_only_owner_creates_teams(world: World) -> None:
    url = f"/workspaces/{world.workspace_id}/teams"
    for who in (world.planner, world.member):
        response = await world.client.post(url, json={"name": "Food"}, headers=who.headers)
        assert response.status_code == 403
    response = await world.client.post(url, json={"name": "Food"}, headers=world.outsider.headers)
    assert response.status_code == 404


async def test_owner_is_planner_on_new_team(world: World) -> None:
    response = await world.client.get(world.team_url(), headers=world.owner.headers)
    body = response.json()
    assert body["is_owner"] is True and body["my_role"] == "planner"


async def test_team_names_are_unique_per_workspace(world: World) -> None:
    response = await world.client.post(
        f"/workspaces/{world.workspace_id}/teams",
        json={"name": "Decor"},
        headers=world.owner.headers,
    )
    assert response.status_code == 409


async def test_members_see_only_their_own_teams(world: World) -> None:
    await world.client.post(
        f"/workspaces/{world.workspace_id}/teams",
        json={"name": "Food"},
        headers=world.owner.headers,
    )
    url = f"/workspaces/{world.workspace_id}/teams"
    owner_view = await world.client.get(url, headers=world.owner.headers)
    member_view = await world.client.get(url, headers=world.member.headers)
    assert sorted(t["name"] for t in owner_view.json()) == ["Decor", "Food"]
    assert [t["name"] for t in member_view.json()] == ["Decor"]


async def test_join_code_shown_to_planners_only(world: World) -> None:
    for who in (world.owner, world.planner):
        response = await world.client.get(world.team_url(), headers=who.headers)
        assert response.json()["join_code"] == world.join_code
    response = await world.client.get(world.team_url(), headers=world.member.headers)
    assert response.json()["join_code"] is None
    assert response.json()["my_role"] == "member"


async def test_team_invisible_to_pending_and_outsiders(world: World) -> None:
    for who in (world.pending, world.outsider):
        for suffix in ("", "/members"):
            response = await world.client.get(world.team_url(suffix), headers=who.headers)
            assert response.status_code == 404


# --- joining ----------------------------------------------------------------------------------


async def test_join_creates_pending_request(world: World) -> None:
    response = await world.client.get("/teams", headers=world.pending.headers)
    [mine] = response.json()
    assert mine["status"] == "pending" and mine["team_name"] == "Decor"


async def test_join_code_is_forgiving_about_case_and_dashes(world: World, make_user) -> None:
    newcomer = await make_user("Newcomer")
    messy = f" {world.join_code[:4].lower()}-{world.join_code[4:].lower()} "
    await join_with_code(world.client, newcomer, messy)


async def test_join_with_unknown_code_is_404(world: World) -> None:
    response = await world.client.post(
        "/teams/join", json={"join_code": "NOPE2345"}, headers=world.outsider.headers
    )
    assert response.status_code == 404


async def test_cannot_join_twice(world: World) -> None:
    for who in (world.pending, world.member, world.owner):
        response = await world.client.post(
            "/teams/join", json={"join_code": world.join_code}, headers=who.headers
        )
        assert response.status_code == 409


# --- roster and approval ----------------------------------------------------------------------


async def test_pending_requests_visible_to_planners_only(world: World) -> None:
    planner_view = await world.client.get(world.team_url("/members"), headers=world.planner.headers)
    member_view = await world.client.get(world.team_url("/members"), headers=world.member.headers)
    assert "pending" in {m["status"] for m in planner_view.json()}
    assert {m["status"] for m in member_view.json()} == {"approved"}
    assert len(planner_view.json()) == 4 and len(member_view.json()) == 3


async def test_member_cannot_approve(world: World) -> None:
    response = await world.client.post(
        world.member_url("pending", "/approve"), headers=world.member.headers
    )
    assert response.status_code == 403


async def test_planner_approves_and_team_becomes_visible(world: World) -> None:
    response = await world.client.post(
        world.member_url("pending", "/approve"), headers=world.planner.headers
    )
    assert response.status_code == 200 and response.json()["approved_at"]

    response = await world.client.get(world.team_url(), headers=world.pending.headers)
    assert response.status_code == 200

    again = await world.client.post(
        world.member_url("pending", "/approve"), headers=world.planner.headers
    )
    assert again.status_code == 409


async def test_cannot_act_on_membership_of_another_team(world: World) -> None:
    other = await world.client.post(
        f"/workspaces/{world.workspace_id}/teams",
        json={"name": "Food"},
        headers=world.owner.headers,
    )
    other_team = other.json()["id"]
    # The "pending" membership belongs to Decor, so addressing it via Food must fail.
    response = await world.client.post(
        f"/teams/{other_team}/members/{world.memberships['pending']}/approve",
        headers=world.owner.headers,
    )
    assert response.status_code == 404


# --- roles --------------------------------------------------------------------------------------


async def test_only_owner_changes_roles(world: World) -> None:
    response = await world.client.patch(
        world.member_url("member"), json={"role": "planner"}, headers=world.planner.headers
    )
    assert response.status_code == 403

    response = await world.client.patch(
        world.member_url("member"), json={"role": "planner"}, headers=world.owner.headers
    )
    assert response.status_code == 200 and response.json()["role"] == "planner"


async def test_owner_role_cannot_change(world: World) -> None:
    response = await world.client.patch(
        world.member_url("owner"), json={"role": "member"}, headers=world.owner.headers
    )
    assert response.status_code == 403


async def test_pending_request_cannot_get_a_role(world: World) -> None:
    response = await world.client.patch(
        world.member_url("pending"), json={"role": "planner"}, headers=world.owner.headers
    )
    assert response.status_code == 409


# --- removal and leaving ------------------------------------------------------------------------


async def test_planner_rejects_request_and_removes_member(world: World) -> None:
    for who in ("pending", "member"):
        response = await world.client.delete(world.member_url(who), headers=world.planner.headers)
        assert response.status_code == 204
    response = await world.client.get(world.team_url(), headers=world.member.headers)
    assert response.status_code == 404  # removed member loses access at once


async def test_member_cannot_remove_others(world: World) -> None:
    response = await world.client.delete(world.member_url("pending"), headers=world.member.headers)
    assert response.status_code == 403


async def test_only_owner_removes_planners(world: World) -> None:
    # Promote the member to a second planner, then let the first planner try to remove them.
    await world.client.patch(
        world.member_url("member"), json={"role": "planner"}, headers=world.owner.headers
    )
    response = await world.client.delete(world.member_url("member"), headers=world.planner.headers)
    assert response.status_code == 403
    response = await world.client.delete(world.member_url("member"), headers=world.owner.headers)
    assert response.status_code == 204


async def test_owner_cannot_be_removed_or_leave(world: World) -> None:
    for who in (world.planner, world.owner):
        response = await world.client.delete(world.member_url("owner"), headers=who.headers)
        assert response.status_code == 403


async def test_anyone_can_leave_or_cancel_their_request(world: World) -> None:
    for name in ("member", "pending"):
        who = getattr(world, name)
        response = await world.client.delete(world.member_url(name), headers=who.headers)
        assert response.status_code == 204
        response = await world.client.get("/teams", headers=who.headers)
        assert response.json() == []


async def test_outsider_gets_404_not_403(world: World) -> None:
    for method, suffix in [("POST", "/approve"), ("DELETE", "")]:
        response = await world.client.request(
            method, world.member_url("pending", suffix), headers=world.outsider.headers
        )
        assert response.status_code == 404


# --- join code rotation -------------------------------------------------------------------------


async def test_planner_rotates_join_code_and_old_one_dies(world: World, make_user) -> None:
    response = await world.client.post(world.team_url("/join-code"), headers=world.member.headers)
    assert response.status_code == 403

    response = await world.client.post(world.team_url("/join-code"), headers=world.planner.headers)
    assert response.status_code == 200
    new_code = response.json()["join_code"]
    assert new_code != world.join_code

    newcomer = await make_user("Newcomer")
    old = await world.client.post(
        "/teams/join", json={"join_code": world.join_code}, headers=newcomer.headers
    )
    assert old.status_code == 404
    await join_with_code(world.client, newcomer, new_code)
