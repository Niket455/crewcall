"""The parts of live updates that need no open socket: who hears a change, and the hub's rules."""

import uuid

import pytest

from app.realtime.hub import MAX_SOCKETS_PER_USER, OUTBOX_SIZE, CloseCode, Hub, RefusedError
from app.realtime.listener import find_recipients
from app.realtime.messages import Change, Signal, TeamAudience, Topic
from app.realtime.publish import USERS_PER_SIGNAL, build_signals, publish


def ids(*people) -> set[uuid.UUID]:
    return {person.user.id for person in people}


@pytest.fixture
def hub() -> Hub:
    hub = Hub()
    hub.open()
    return hub


# --- who hears it -------------------------------------------------------------------------------


def team_signal(world, team: TeamAudience, *named) -> Signal:
    change = Change(topic=Topic.TASK, team_id=uuid.UUID(world.team_id))
    return Signal(change=change, team=team, user_ids=sorted(ids(*named)))


def everybody(world) -> set[uuid.UUID]:
    return ids(world.owner, world.planner, world.member, world.pending, world.outsider)


async def test_everyone_means_approved_members_only(world, db_session) -> None:
    signal = team_signal(world, TeamAudience.EVERYONE)
    heard = await find_recipients(db_session, signal, everybody(world))
    assert heard == ids(world.owner, world.planner, world.member)


async def test_planners_audience_excludes_members(world, db_session) -> None:
    signal = team_signal(world, TeamAudience.PLANNERS)
    heard = await find_recipients(db_session, signal, everybody(world))
    assert heard == ids(world.owner, world.planner)


async def test_named_users_hear_it_besides_the_team(world, db_session) -> None:
    # e.g. a pending person whose request was just declined
    signal = team_signal(world, TeamAudience.PLANNERS, world.pending)
    heard = await find_recipients(db_session, signal, everybody(world))
    assert heard == ids(world.owner, world.planner, world.pending)


async def test_only_connected_users_are_returned(world, db_session) -> None:
    signal = team_signal(world, TeamAudience.EVERYONE, world.pending)
    assert await find_recipients(db_session, signal, ids(world.member)) == ids(world.member)


async def test_a_removed_member_hears_nothing_more(world, db_session) -> None:
    removed = await world.client.delete(world.member_url("member"), headers=world.owner.headers)
    assert removed.status_code == 204
    signal = team_signal(world, TeamAudience.EVERYONE)
    assert await find_recipients(db_session, signal, ids(world.member)) == set()


# --- signals ------------------------------------------------------------------------------------


def test_many_named_users_are_split_and_the_team_is_told_once() -> None:
    users = [uuid.uuid4() for _ in range(USERS_PER_SIGNAL * 2 + 1)]
    change = Change(
        topic=Topic.NOTIFICATION, team_id=uuid.uuid4(), event_id=uuid.uuid4(), task_id=uuid.uuid4()
    )
    signals = build_signals(change, TeamAudience.PLANNERS, users)
    assert [s.team for s in signals] == ["planners", "nobody", "nobody"]
    assert sorted(u for s in signals for u in s.user_ids) == sorted(users)
    assert all(len(s.model_dump_json().encode()) < 8000 for s in signals)  # Postgres's limit


def test_nobody_to_tell_means_no_signal() -> None:
    assert build_signals(Change(topic=Topic.TASK), TeamAudience.NOBODY, [None]) == []


async def test_a_team_audience_needs_a_team(db_session) -> None:
    with pytest.raises(ValueError):
        await publish(db_session, Topic.TASK, team=TeamAudience.EVERYONE)


# --- the hub ------------------------------------------------------------------------------------


async def test_hub_sends_to_every_socket_of_the_named_users_only(hub) -> None:
    asha, ravi = uuid.uuid4(), uuid.uuid4()
    phone, laptop, other = hub.connect(asha), hub.connect(asha), hub.connect(ravi)
    hub.send([asha, uuid.uuid4()], "hello")
    assert phone.outbox.get_nowait() == laptop.outbox.get_nowait() == "hello"
    assert other.outbox.empty()


async def test_hub_forgets_closed_sockets(hub) -> None:
    connection = hub.connect(uuid.uuid4())
    hub.disconnect(connection)
    hub.disconnect(connection)  # harmless twice
    assert hub.user_ids == set()


async def test_hub_limits_sockets_per_user(hub) -> None:
    user = uuid.uuid4()
    connections = [hub.connect(user) for _ in range(MAX_SOCKETS_PER_USER)]
    with pytest.raises(RefusedError) as refused:
        hub.connect(user)
    assert refused.value.code == CloseCode.TOO_MANY
    hub.connect(uuid.uuid4())  # other people are unaffected
    hub.disconnect(connections[0])
    hub.connect(user)


async def test_a_client_that_cannot_keep_up_is_closed(hub) -> None:
    user = uuid.uuid4()
    connection = hub.connect(user)
    for _ in range(OUTBOX_SIZE):
        hub.send([user], "x")
    assert not connection.closing.done()
    hub.send([user], "x")
    assert connection.closing.result() == CloseCode.TRY_LATER


async def test_hub_turns_clients_away_while_not_receiving_changes(hub) -> None:
    connection = hub.connect(uuid.uuid4())
    hub.shut()
    assert connection.closing.result() == CloseCode.TRY_LATER
    with pytest.raises(RefusedError) as refused:
        hub.connect(uuid.uuid4())
    assert refused.value.code == CloseCode.TRY_LATER
    hub.open()
    hub.connect(uuid.uuid4())
