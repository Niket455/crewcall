"""Request ids and access lines (app/request_ids.py), on a small app and on a real request."""

import json
import logging
import re
import uuid
from collections.abc import Iterator

import httpx2
import pytest
from fastapi import FastAPI

from app import logs
from app.request_ids import HEADER, RequestIdMiddleware

NEW_ID = re.compile(r"[0-9a-f]{32}")


@pytest.fixture
def lines() -> Iterator[list[dict]]:
    """Lines written on app.*, formatted as production writes them, at the moment they're written
    (the request's context is gone afterwards)."""
    found: list[dict] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            found.append(json.loads(logs.JsonFormatter().format(record)))

    handler = Capture()
    logger = logging.getLogger("app")
    logger.addHandler(handler)
    yield found
    logger.removeHandler(handler)


def small_app() -> FastAPI:
    app = FastAPI()

    @app.get("/items/{item_id}")
    async def item(item_id: str) -> dict:
        logging.getLogger("app.test").info("inside")
        return {"id": item_id}

    @app.get("/boom")
    async def boom() -> dict:
        raise RuntimeError("Key (email)=(asha@example.com) already exists")

    app.add_middleware(RequestIdMiddleware)
    return app


@pytest.fixture
async def small() -> httpx2.AsyncClient:
    transport = httpx2.ASGITransport(app=small_app())
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_a_good_incoming_id_is_kept(small, lines) -> None:
    response = await small.get("/items/1", headers={HEADER: "3f9a1c2e-abcd"})
    assert response.headers[HEADER] == "3f9a1c2e-abcd"
    assert [line["request_id"] for line in lines] == ["3f9a1c2e-abcd"] * 2  # inside + access


@pytest.mark.parametrize(
    "bad",
    ["short", "x" * 65, "has space here", "line\\nbreak-injected", "semi;colon12", "ünïcode12"],
)
async def test_a_bad_incoming_id_is_replaced(small, bad) -> None:
    response = await small.get("/items/1", headers={HEADER: bad.encode("utf-8")})
    assert NEW_ID.fullmatch(response.headers[HEADER])


async def test_every_request_gets_its_own_id(small) -> None:
    first = (await small.get("/items/1")).headers[HEADER]
    second = (await small.get("/items/1")).headers[HEADER]
    assert NEW_ID.fullmatch(first) and NEW_ID.fullmatch(second) and first != second


async def test_one_access_line_with_the_route_template(small, lines) -> None:
    response = await small.get("/items/ABC123?secret=1", headers={HEADER: "abcdefgh"})
    access = [line for line in lines if line["logger"] == "app.access"]
    assert len(access) == 1
    [line] = access
    assert line["msg"] == "request"
    assert line["method"] == "GET"
    assert line["route"] == "/items/{item_id}"  # never the real path or the query string
    assert line["status"] == 200 == response.status_code
    assert isinstance(line["ms"], float)
    assert "ABC123" not in json.dumps(lines) and "secret" not in json.dumps(lines)


async def test_unknown_paths_have_no_route(small, lines) -> None:
    await small.get("/join/ABC123")
    [line] = lines
    assert line["status"] == 404 and "route" not in line
    assert "ABC123" not in json.dumps(line)


async def test_an_error_gives_a_500_with_the_id(small, lines) -> None:
    response = await small.get("/boom", headers={HEADER: "case-1234"})
    assert response.status_code == 500
    assert response.headers[HEADER] == "case-1234"
    assert response.json() == {"detail": "Something went wrong", "request_id": "case-1234"}
    error, access = lines
    assert error["logger"] == "app.errors" and error["error"] == "RuntimeError"
    assert error["request_id"] == "case-1234"
    assert access["status"] == 500 and access["level"] == "error"
    assert "asha@example.com" not in json.dumps(lines)


class FakeRoute:
    path = "/ws"


async def run_socket(app, incoming: list[dict]) -> list[dict]:
    sent: list[dict] = []

    async def receive() -> dict:
        return incoming.pop(0)

    async def send(message: dict) -> None:
        sent.append(message)

    scope = {"type": "websocket", "path": "/ws", "headers": [], "route": FakeRoute()}
    await RequestIdMiddleware(app)(scope, receive, send)
    return sent


async def test_one_line_when_the_server_closes_a_socket(lines) -> None:
    async def socket(scope, receive, send) -> None:
        await receive()
        await send({"type": "websocket.accept"})
        logs.set_user(uuid.UUID(int=7), is_demo=False)
        await send({"type": "websocket.close", "code": 4401})

    await run_socket(socket, [{"type": "websocket.connect"}])
    [line] = lines
    assert line["msg"] == "websocket closed"
    assert line["route"] == "/ws"
    assert line["close_code"] == 4401 and line["closed_by"] == "server"
    assert line["user_id"] == "00000000-0000-0000-0000-000000000007"
    assert isinstance(line["seconds_open"], float)
    assert NEW_ID.fullmatch(line["request_id"])


async def test_one_line_when_the_client_leaves(lines) -> None:
    async def socket(scope, receive, send) -> None:
        await receive()
        await send({"type": "websocket.accept"})
        await receive()

    await run_socket(
        socket, [{"type": "websocket.connect"}, {"type": "websocket.disconnect", "code": 1001}]
    )
    [line] = lines
    assert line["close_code"] == 1001 and line["closed_by"] == "client"


async def test_no_line_for_a_socket_never_accepted(lines) -> None:
    async def socket(scope, receive, send) -> None:
        await receive()
        await send({"type": "websocket.close", "code": 1008})

    await run_socket(socket, [{"type": "websocket.connect"}])
    assert lines == []


async def test_a_real_request_writes_one_allowed_line(client, make_user, lines) -> None:
    """Through the whole app: the auth dependency names the user, the route is the template."""
    user = await make_user("Asha")
    response = await client.get(
        "/tasks/mine?done=true&limit=5", headers=user.headers | {HEADER: "real-req-0001"}
    )
    assert response.status_code == 200
    assert response.headers[HEADER] == "real-req-0001"
    [line] = [line for line in lines if line["logger"] == "app.access"]
    assert line.pop("ts")
    assert line.pop("ms") >= 0
    assert line == {
        "level": "info",
        "logger": "app.access",
        "msg": "request",
        "request_id": "real-req-0001",
        "user_id": user.id,
        "method": "GET",
        "route": "/tasks/mine",
        "status": 200,
    }
    text = json.dumps(lines)
    assert user.user.email not in text and "Bearer" not in text and "limit=5" not in text
