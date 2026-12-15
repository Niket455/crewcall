"""Check a deployed site from the outside, the way two real people would use it.

It signs up a planner and a helper with random passwords, then checks:
- login, and staying signed in (the refresh cookie rotates, and an old one is refused);
- a live change reaches the other person, and how fast;
- guessing a password is stopped, and a made-up address doesn't help;
- one reminder arrives from pg_cron, and the next two scans don't repeat it (~4 minutes).

It deletes its workspace (team, event and task with it) at the end, even after a failure. The app
can't delete accounts, so it prints the SQL that removes exactly the two it made.

Run from backend/ (needs requirements-dev.txt):
    python scripts/live_check.py --web https://your-app.vercel.app --api https://your-api.onrender.com
"""

import argparse
import asyncio
import json
import secrets
import sys
import time
from datetime import UTC, datetime, timedelta

import httpx2
from websockets.asyncio.client import connect

OUR_HEADER = {"x-crewcall": "1"}  # the session handlers refuse calls without it
COOKIE = "cc_refresh"
results: list[bool] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}{f'  ({detail})' if detail else ''}", flush=True)


class Person:
    """One signed-in browser: its own cookie jar, talking only to the website."""

    def __init__(self, web: str, name: str, run: str) -> None:
        self.http = httpx2.AsyncClient(base_url=web, timeout=90)  # a sleeping API takes ~50 s
        self.name = name
        self.email = f"live-check-{run}-{name}@example.com"
        self.password = secrets.token_urlsafe(24)
        self.token = ""
        self.id = ""

    async def api(self, method: str, path: str, body: object = None):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        response = await self.http.request(method, f"/api{path}", json=body, headers=headers)
        if response.is_error:
            raise RuntimeError(f"{method} {path}: {response.status_code} {response.text[:200]}")
        return response.json() if response.content else None

    async def session(self, action: str, body: object = None, cookie: str | None = None):
        headers = OUR_HEADER | ({"Cookie": f"{COOKIE}={cookie}"} if cookie else {})
        return await self.http.post(f"/session/{action}", json=body, headers=headers)

    async def sign_up(self) -> None:
        body = {"email": self.email, "password": self.password, "full_name": f"Check {self.name}"}
        response = await self.session("register", body)
        response.raise_for_status()
        self.id = response.json()["id"]

    async def log_in(self) -> float:
        start = time.perf_counter()
        response = await self.session("login", {"email": self.email, "password": self.password})
        response.raise_for_status()
        self.token = response.json()["access_token"]
        return time.perf_counter() - start


async def check_session(web: str, person: Person) -> None:
    took = await person.log_in()
    check("login", (await person.api("GET", "/auth/me"))["email"] == person.email, f"{took:.1f} s")
    old = person.http.cookies.get(COOKIE)
    response = await person.session("refresh")
    check("stays signed in after a page reload", response.status_code == 200)
    check("the refresh cookie changes each time", person.http.cookies.get(COOKIE) != old)
    async with httpx2.AsyncClient(base_url=web, timeout=90) as thief:
        stolen = await thief.post(
            "/session/refresh", headers=OUR_HEADER | {"Cookie": f"{COOKIE}={old}"}
        )
    check("an old refresh cookie is refused", stolen.status_code == 401)
    again = await person.session("refresh")
    check("reusing an old cookie signs that login out", again.status_code == 401)
    await person.log_in()


async def check_guessing(web: str, run_id: str) -> None:
    """Ten wrong passwords, then no more. For an email nobody has, so no account is affected."""
    guess = {"email": f"live-check-{run_id}-nobody@example.com", "password": "a wrong guess"}
    async with httpx2.AsyncClient(base_url=web, timeout=90) as http:

        async def try_once(**headers: str) -> int:
            response = await http.post("/session/login", json=guess, headers=OUR_HEADER | headers)
            return response.status_code

        tries = [await try_once() for _ in range(11)]
        check("ten wrong passwords, then a wait", tries == [401] * 10 + [429], str(tries[-2:]))
        fake = {name: "203.0.113.9" for name in ("x-real-ip", "x-forwarded-for", "x-visitor-ip")}
        check("a made-up address gives no new tries", await try_once(**fake) == 429)


async def next_change(socket, topic: str, timeout: float) -> dict | None:
    """The next live message about this topic, or None if none comes in time."""
    try:
        async with asyncio.timeout(timeout):
            while True:
                message = json.loads(await socket.recv())
                if message["type"] == "change" and message["topic"] == topic:
                    return message
    except TimeoutError:
        return None


async def check_live_and_reminder(api: str, planner: Person, helper: Person, team_id: str) -> None:
    today = datetime.now(UTC).date()
    event = await planner.api(
        "POST",
        f"/teams/{team_id}/events",
        {
            "name": "Live check event",
            "timezone": "Asia/Kolkata",
            "starts_on": str(today),
            "ends_on": str(today + timedelta(days=1)),
        },
    )
    async with connect(api.replace("http", "ws", 1) + "/ws") as socket:
        await socket.send(json.dumps({"type": "auth", "token": helper.token}))
        ready = json.loads(await asyncio.wait_for(socket.recv(), 30))
        check("live connection opens", ready == {"type": "ready"})

        start = time.perf_counter()
        due = datetime.now(UTC) + timedelta(minutes=90)
        task = await planner.api(
            "POST",
            f"/events/{event['id']}/tasks",
            {"title": "Live check task", "assignee_id": helper.id, "due_at": due.isoformat()},
        )
        change = await next_change(socket, "task", 10)
        took = f"{time.perf_counter() - start:.1f} s including the save"
        check("helper hears about a new task", bool(change), took)
        check("it is about that task", bool(change) and change.get("task_id") == task["id"])

        print("      waiting up to 2.5 minutes for the reminder job...", flush=True)
        heard = await next_change(socket, "notification", 150)
        check("helper hears about the reminder live", bool(heard))

    async def reminders() -> list[str]:
        return [n["kind"] for n in await helper.api("GET", "/notifications")]

    check("the reminder is there", await reminders() == ["due_2h"])
    print("      waiting for two more scans...", flush=True)
    await asyncio.sleep(130)
    after = await reminders()
    check("still exactly one after two more scans", after == ["due_2h"], f"{len(after)} found")


async def run(web: str, api: str) -> None:
    run_id = secrets.token_hex(4)
    planner, helper = Person(web, "planner", run_id), Person(web, "helper", run_id)
    workspace = None
    try:
        for person in (planner, helper):
            await person.sign_up()
        check("sign up", True)
        await check_session(web, planner)
        await check_guessing(web, run_id)
        await helper.log_in()
        workspace = await planner.api("POST", "/workspaces", {"name": f"Live check {run_id}"})
        team = await planner.api("POST", f"/workspaces/{workspace['id']}/teams", {"name": "Crew"})
        await helper.api("POST", "/teams/join", {"join_code": team["join_code"]})
        members = await planner.api("GET", f"/teams/{team['id']}/members")
        waiting = next(m for m in members if m["status"] == "pending")
        await planner.api("POST", f"/teams/{team['id']}/members/{waiting['id']}/approve")
        check("helper joins by code and is let in", True)
        await check_live_and_reminder(api, planner, helper, team["id"])
    except Exception as error:
        check("ran to the end", False, f"{type(error).__name__}: {error}")
    finally:
        if workspace:
            await planner.log_in()  # a fresh token: the run may have outlived the first one
            await planner.api("DELETE", f"/workspaces/{workspace['id']}")
            check("test workspace deleted", await planner.api("GET", "/workspaces") == [])
        for person in (planner, helper):
            await person.session("logout")
            await person.http.aclose()
        print("\nTo remove the two accounts, run this in the Supabase SQL editor:")
        print(f"delete from users where email in ('{planner.email}', '{helper.email}')")
        print("returning email;")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--web", required=True, help="the website, e.g. https://x.vercel.app")
    parser.add_argument("--api", required=True, help="the API itself, for the live connection")
    args = parser.parse_args()
    asyncio.run(run(args.web.rstrip("/"), args.api.rstrip("/")))
    print(f"\n{sum(results)} of {len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
