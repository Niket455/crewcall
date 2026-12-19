"""The log formatter writes only allowed fields, whatever a call attaches to its record."""

import json
import logging
import sys
import uuid

import pytest

from app import logs

FORBIDDEN = {
    "email": "asha@example.com",
    "authorization": "Bearer secret-token",
    "cookie": "refresh=abc",
    "x_internal_secret": "s3cret",
    "password": "hunter2",
    "ip": "203.0.113.9",
    "query": "done=true&limit=5",
    "path": "/join/ABC123",
    "body": '{"title": "Book the band"}',
    "prompt": "Plan a wedding for Asha and Ravi",
}


def record(msg: str = "hello", *, exc_info=None, **extra) -> logging.LogRecord:
    rec = logging.LogRecord("app.test", logging.INFO, __file__, 1, msg, None, exc_info)
    rec.__dict__.update(extra)
    return rec


@pytest.fixture
def context():
    token = logs.start(logs.LogContext(request_id="req-12345678"))
    yield logs.current()
    logs.end(token)


@pytest.mark.parametrize("formatter", [logs.JsonFormatter(), logs.TextFormatter()])
def test_fields_outside_the_allow_list_are_dropped(formatter, context) -> None:
    line = formatter.format(record(**FORBIDDEN, method="GET", status=200))
    for value in FORBIDDEN.values():
        assert value not in line
    for name in FORBIDDEN:
        assert name not in line
    assert "GET" in line and "200" in line and "req-12345678" in line


def test_json_line_has_the_common_fields(context) -> None:
    user_id = uuid.uuid4()
    logs.set_user(user_id, is_demo=True)
    line = json.loads(logs.JsonFormatter().format(record(route="/tasks/{task_id}", ms=12.4)))
    assert line.pop("ts").endswith("Z")
    assert line == {
        "level": "info",
        "logger": "app.test",
        "msg": "hello",
        "request_id": "req-12345678",
        "user_id": str(user_id),
        "demo": True,
        "route": "/tasks/{task_id}",
        "ms": 12.4,
    }


def test_demo_is_only_written_for_demo_accounts(context) -> None:
    logs.set_user(uuid.uuid4(), is_demo=False)
    assert "demo" not in json.loads(logs.JsonFormatter().format(record()))


def test_allowed_fields_take_plain_values_only(context) -> None:
    # A whole object in an allowed field could still smuggle a body in.
    line = json.loads(
        logs.JsonFormatter().format(record(route={"body": "secret"}, method="x" * 500))
    )
    assert "route" not in line
    assert len(line["method"]) == logs.MAX_VALUE_LENGTH


def test_no_context_outside_a_request() -> None:
    line = json.loads(logs.JsonFormatter().format(record()))
    assert set(line) == {"ts", "level", "logger", "msg"}


def test_json_errors_keep_type_and_stack_but_never_the_message() -> None:
    try:
        raise ValueError("Key (email)=(asha@example.com) already exists")
    except ValueError:
        exc_info = sys.exc_info()
    line = json.loads(logs.JsonFormatter().format(record(exc_info=exc_info)))
    assert line["error"] == "ValueError"
    assert any("test_json_errors_keep_type_and_stack" in frame for frame in line["stack"])
    assert "asha@example.com" not in json.dumps(line)


def test_uvicorn_socket_lines_are_dropped() -> None:
    drop = logs._DropUvicornSocketLines()
    accepted = logging.LogRecord(
        "uvicorn.error",
        logging.INFO,
        "",
        1,
        '%s - "WebSocket %s" [accepted]',
        ("1.2.3.4", "/ws"),
        None,
    )
    started = logging.LogRecord("uvicorn.error", logging.INFO, "", 1, "Started server", None, None)
    assert not drop.filter(accepted)
    assert drop.filter(started)
