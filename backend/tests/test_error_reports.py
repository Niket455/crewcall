"""Error reports (app/error_reports.py): what reaches Sentry, and /health/db."""

import copy
import uuid
from collections.abc import Iterator

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from app import error_reports, logs, main
from app.config import Settings
from app.request_ids import HEADER

SECRET_EVENT = {
    "request": {
        "url": "http://api/tasks/1?token=abc",
        "method": "PATCH",
        "query_string": "token=abc",
        "cookies": {"refresh": "r-token"},
        "headers": {
            "Authorization": "Bearer a-token",
            "Cookie": "refresh=r-token",
            "X-Internal-Secret": "s3cret",
            "X-Visitor-IP": "203.0.113.9",
            "User-Agent": "Mozilla/5.0",
        },
        "data": {"title": "Book the band", "email": "asha@example.com"},
        "env": {"REMOTE_ADDR": "203.0.113.9"},
    },
    "user": {"id": "spoofed", "email": "asha@example.com", "ip_address": "203.0.113.9"},
    "extra": {"email": "asha@example.com", "status": 500},
    "exception": {
        "values": [
            {
                "type": "UniqueViolation",
                "module": "psycopg.errors",
                "value": "Key (email)=(asha@example.com) already exists",
            },
            {"type": "RuntimeError", "module": "builtins", "value": "the board broke"},
        ]
    },
    "breadcrumbs": {
        "values": [{"category": "httplib", "data": {"url": "https://x/?key=k"}, "message": "GET"}]
    },
}


def test_scrub_keeps_only_what_we_chose() -> None:
    user_id = uuid.uuid4()
    token = logs.start(logs.LogContext(request_id="case-1234", user_id=user_id, demo=True))
    try:
        event = error_reports.scrub(copy.deepcopy(SECRET_EVENT))
    finally:
        logs.end(token)

    assert event["request"] == {"method": "PATCH", "headers": {"User-Agent": "Mozilla/5.0"}}
    assert event["user"] == {"id": str(user_id)}
    assert event["tags"] == {"request_id": "case-1234", "demo": "true"}
    assert event["extra"] == {"status": 500}
    database, ours = event["exception"]["values"]
    assert database["value"] == error_reports.HIDDEN and ours["value"] == "the board broke"
    assert "data" not in event["breadcrumbs"]["values"][0]
    text = repr(event)
    for secret in ("asha@example.com", "a-token", "r-token", "s3cret", "203.0.113.9", "Book the"):
        assert secret not in text


def test_scrub_outside_a_request_sends_no_user() -> None:
    event = error_reports.scrub({"user": {"email": "asha@example.com"}})
    assert event["user"] == {} and event["tags"] == {}


def test_off_without_a_dsn() -> None:
    assert error_reports.init(Settings(app_env="dev", sentry_dsn="")) is False


class Capture(Transport):
    def __init__(self, options=None) -> None:
        super().__init__(options)
        self.events: list[dict] = []

    def capture_envelope(self, envelope) -> None:
        if (event := envelope.get_event()) is not None:
            self.events.append(event)


@pytest.fixture
def sent(monkeypatch) -> Iterator[list[dict]]:
    """A real Sentry client with our settings, sending into a list instead of the network."""
    capture = Capture()
    real_init = sentry_sdk.init
    monkeypatch.setattr(
        error_reports.sentry_sdk, "init", lambda **options: real_init(**options, transport=capture)
    )
    assert error_reports.init(Settings(app_env="test", sentry_dsn="https://key@o1.invalid/1"))
    yield capture.events
    sentry_sdk.get_global_scope().set_client(None)


async def test_an_unhandled_error_is_reported_without_personal_data(
    client, make_user, sent, monkeypatch
) -> None:
    async def broken(*_args, **_kwargs):
        raise RuntimeError("the board broke")

    monkeypatch.setattr("app.api.events.task_service.list_my_tasks", broken)
    user = await make_user("Asha")
    response = await client.get(
        "/tasks/mine?done=true&limit=5",
        headers=user.headers | {HEADER: "case-5678", "Cookie": "refresh=r-token"},
    )
    assert response.status_code == 500
    assert response.json()["request_id"] == "case-5678"

    [event] = sent
    assert event["exception"]["values"][-1]["value"] == "the board broke"
    assert event["tags"]["request_id"] == "case-5678"
    assert event["user"] == {"id": user.id}
    assert event["transaction"] == "/tasks/mine"  # the route template, never the real URL
    assert set(event["request"]) <= {"method", "headers"}
    assert all(
        "vars" not in frame for frame in event["exception"]["values"][0]["stacktrace"]["frames"]
    )
    # Not the whole event: Sentry also sends a few source lines around each frame, and this
    # test's own lines contain the URL.
    text = repr({key: value for key, value in event.items() if key != "exception"})
    for secret in (user.user.email, "Bearer", "r-token", "limit=5", "Asha"):
        assert secret not in text


async def test_answers_like_404_are_not_reported(client, make_user, sent) -> None:
    user = await make_user()
    response = await client.get(f"/tasks/{uuid.uuid4()}/comments", headers=user.headers)
    assert response.status_code == 404
    assert sent == []


async def test_health_db_says_ok(client) -> None:
    response = await client.get("/health/db")
    assert response.status_code == 200
    assert response.json()["db"] == "ok" and response.json()["ms"] >= 0


async def test_health_db_says_down_without_details(client, monkeypatch) -> None:
    class Down:
        def connect(self):
            raise OSError("could not connect to db.secret-host.example:5432 as postgres")

    monkeypatch.setattr(main, "get_engine", lambda: Down())
    response = await client.get("/health/db")
    assert response.status_code == 503
    assert response.json() == {"db": "down"}
