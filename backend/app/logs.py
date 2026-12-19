"""Log lines: what they may contain, and how they look.

One rule, enforced here and not by being careful at each call: a line carries its message plus
only the fields in FIELDS. Anything else attached to a record (`extra={"email": ...}`, headers,
bodies) is dropped by the formatter, so it can never reach Render's log.

- `LogContext` (a contextvar) holds what every line written during a request or a job shares:
  request id, user id, demo flag, job id. The request-id middleware (app/request_ids.py) sets it
  for each request, the auth dependency fills in the user, the worker sets it for each job.
- `JsonFormatter`: one JSON object per line, for production (Render's log viewer filters on
  fields). An exception is written as its type and stack frames, never its message: database
  errors quote the values they failed on (an email, a task title).
- `TextFormatter`: `INFO app.access request method=GET ...`, for a terminal. Same field rule; the
  full traceback stays, because it only ever lands on the developer's own screen (production
  refuses LOG_FORMAT=text, see app/config.py).
"""

import contextvars
import json
import logging
import traceback
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

# Everything a line may carry besides ts, level, logger and msg. Keep it to ids, numbers and
# route templates: never headers, cookies, tokens, emails, names, IP addresses, query strings,
# bodies or AI prompt/answer text (docs/phase-6-hardening.md, section 4.2).
FIELDS = (
    "request_id",
    "method",
    "route",  # the route template ("/tasks/{task_id}"), never the real path
    "status",
    "ms",
    "user_id",
    "demo",
    "job_id",
    "close_code",
    "closed_by",
    "seconds_open",
)
_CONTEXT_FIELDS = ("request_id", "user_id", "demo", "job_id")
MAX_VALUE_LENGTH = 200
MAX_FRAMES = 30

LogFormat = Literal["text", "json"]


@dataclass
class LogContext:
    """Shared by every line written while one request or job runs.

    Mutable on purpose: the middleware sets it once, and code further down (the auth dependency)
    fills in fields. A contextvar set deep inside a request would not reliably be seen by the
    middleware afterwards; a field changed on the same object always is.
    """

    request_id: str | None = None
    user_id: uuid.UUID | None = None
    demo: bool | None = None
    job_id: uuid.UUID | None = None


_context: contextvars.ContextVar[LogContext | None] = contextvars.ContextVar(
    "log_context", default=None
)


def current() -> LogContext | None:
    return _context.get()


def start(context: LogContext) -> contextvars.Token:
    """Make `context` the one for this request or job. Pass the token to `end()`."""
    return _context.set(context)


def end(token: contextvars.Token) -> None:
    _context.reset(token)


def set_user(user_id: uuid.UUID, is_demo: bool) -> None:
    """Record who is signed in, for the rest of this request's lines."""
    context = _context.get()
    if context is not None:
        context.user_id = user_id
        context.demo = True if is_demo else None  # only demo lines say so


def fields(record: logging.LogRecord) -> dict[str, str | int | float | bool]:
    """The allowed fields of a record: the shared context first, then the line's own `extra`."""
    found: dict[str, object] = {}
    context = _context.get()
    if context is not None:
        for name in _CONTEXT_FIELDS:
            found[name] = getattr(context, name)
    for name in FIELDS:
        if name in record.__dict__:
            found[name] = record.__dict__[name]
    return {name: clean for name, value in found.items() if (clean := _scalar(value)) is not None}


def _scalar(value: object) -> str | int | float | bool | None:
    # Only plain values: a dict or object in an allowed field could still carry a whole body.
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, str):
        return value[:MAX_VALUE_LENGTH]
    return None


def _stack(exc_info) -> list[str]:
    frames = traceback.extract_tb(exc_info[2])[-MAX_FRAMES:]
    return [f"{_short(frame.filename)}:{frame.lineno} in {frame.name}" for frame in frames]


def _short(path: str) -> str:
    path = path.replace("\\", "/")
    for marker in ("/site-packages/", "/backend/"):
        if marker in path:
            return path.rsplit(marker, 1)[1]
    return path


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
            **fields(record),
        }
        if record.exc_info and record.exc_info[0] is not None:
            line["error"] = record.exc_info[0].__name__
            line["stack"] = _stack(record.exc_info)
        return json.dumps(line, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    def __init__(self) -> None:
        super().__init__("%(levelname)s %(name)s %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        # Not super().format(): it would also add record.stack_info and cache exc_text.
        line = f"{record.levelname} {record.name} {record.getMessage()}"
        extras = " ".join(f"{name}={value}" for name, value in fields(record).items())
        if extras:
            line = f"{line} {extras}"
        if record.exc_info:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        return line


class _DropUvicornSocketLines(logging.Filter):
    """Uvicorn writes `<client address> - "WebSocket /ws?..." [accepted]` for every socket, even
    with --no-access-log. That is an IP address and a query string; our own line replaces it."""

    def filter(self, record: logging.LogRecord) -> bool:
        return not (
            record.name == "uvicorn.error"
            and isinstance(record.msg, str)
            and record.msg.startswith('%s - "WebSocket ')
        )


_MARK = "_crewcall_handler"


def configure(log_format: LogFormat) -> None:
    """Send our lines (`app.*`) and uvicorn's to stderr through one formatter. Safe to repeat.

    Run when app.main is imported, which uvicorn does after setting up its own logging, so this
    replaces uvicorn's handlers rather than being replaced by them.
    """
    handler = logging.StreamHandler()
    setattr(handler, _MARK, True)
    handler.setFormatter(JsonFormatter() if log_format == "json" else TextFormatter())
    handler.addFilter(_DropUvicornSocketLines())

    app_logger = logging.getLogger("app")
    app_logger.handlers = [h for h in app_logger.handlers if not getattr(h, _MARK, False)]
    app_logger.addHandler(handler)
    app_logger.setLevel(logging.INFO)

    # "uvicorn" carries uvicorn.error (startup, shutdown, its own errors). uvicorn.access is
    # switched off with --no-access-log: it prints client addresses and full paths.
    logging.getLogger("uvicorn").handlers = [handler]
