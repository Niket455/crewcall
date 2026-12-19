"""Request ids and the one access line per request.

A pure ASGI middleware, not Starlette's BaseHTTPMiddleware: that one runs the endpoint in a
separate task (so a contextvar set there doesn't come back), buffers streamed responses, and
doesn't see WebSockets at all. This one wraps `send`/`receive` and sees everything.

For each HTTP request or WebSocket:
- the id: the caller's `X-Request-ID` if it is 8-64 letters, digits or dashes (anything else could
  put made-up text into our logs), otherwise a new uuid4 hex. Kept in the log context, so every
  line written meanwhile carries it; returned as the `X-Request-ID` header.
- an unhandled error: logged with its stack, answered with a 500 whose body carries the id, so a
  person can read out the code from the error screen and we find the exact lines.
- when it ends, one line on `app.access`: method, route template, status, ms (HTTP), or
  close_code, closed_by and seconds_open (WebSocket).
"""

import logging
import re
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import logs

HEADER = "X-Request-ID"
_VALID = re.compile(r"[A-Za-z0-9-]{8,64}")

access_log = logging.getLogger("app.access")
error_log = logging.getLogger("app.errors")


def incoming_id(scope: Scope) -> str | None:
    for name, value in scope.get("headers", ()):
        if name == b"x-request-id":
            text = value.decode("latin-1")
            return text if _VALID.fullmatch(text) else None
    return None


def _route(scope: Scope) -> str | None:
    # Set by the router when a route matched; None for a 404. Its path is the template.
    route = scope.get("route")
    return getattr(route, "path", None)


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)  # lifespan
            return
        context = logs.LogContext(request_id=incoming_id(scope) or uuid.uuid4().hex)
        token = logs.start(context)
        try:
            if scope["type"] == "http":
                await self._http(scope, receive, send, context.request_id)
            else:
                await self._websocket(scope, receive, send)
        finally:
            logs.end(token)

    async def _http(self, scope: Scope, receive: Receive, send: Send, request_id: str) -> None:
        began = time.perf_counter()
        status: int | None = None

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            error_log.exception("Unhandled error")
            if status is None:
                body = {"detail": "Something went wrong", "request_id": request_id}
                await JSONResponse(body, status_code=500)(scope, receive, send_with_id)
            else:
                # The response had already begun; all we can do is cut it short. Not re-raised:
                # uvicorn would log it again, through its own formatter.
                status = 500
        finally:
            ms = round((time.perf_counter() - began) * 1000, 1)
            access_log.log(
                logging.ERROR if status is None or status >= 500 else logging.INFO,
                "request",
                extra={
                    "method": scope["method"],
                    "route": _route(scope),
                    "status": status,
                    "ms": ms,
                },
            )

    async def _websocket(self, scope: Scope, receive: Receive, send: Send) -> None:
        opened: float | None = None
        close_code: int | None = None
        closed_by: str | None = None

        async def watched_send(message: Message) -> None:
            nonlocal opened, close_code, closed_by
            if message["type"] == "websocket.accept":
                opened = time.perf_counter()
            elif message["type"] == "websocket.close" and close_code is None:
                close_code, closed_by = message.get("code", 1000), "server"
            await send(message)

        async def watched_receive() -> Message:
            nonlocal close_code, closed_by
            message = await receive()
            if message["type"] == "websocket.disconnect" and close_code is None:
                close_code, closed_by = message.get("code", 1005), "client"
            return message

        try:
            await self.app(scope, watched_receive, watched_send)
        except Exception:
            # Not re-raised, for the same reason as above; uvicorn closes the socket.
            error_log.exception("Unhandled error")
        finally:
            if opened is not None:
                access_log.info(
                    "websocket closed",
                    extra={
                        "route": _route(scope),
                        "close_code": close_code,
                        "closed_by": closed_by,
                        "seconds_open": round(time.perf_counter() - opened, 1),
                    },
                )
