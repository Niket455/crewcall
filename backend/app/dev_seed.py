"""A realistic dev/demo world: "Sharma Weddings" with two teams, a 4-day wedding and a dinner.

Everything goes through the real services (register, create team, join + approve, create
event/function/task, change status, comment), so the same rules apply as in the app and the
activity log fills up naturally ("Mohan marked it Done").

Dates move with today: the wedding started yesterday (Asia/Kolkata), so any time you seed you get
done, late, at-risk, stuck and unassigned tasks. A few event-wide tasks are timed from *now*
("due in 1 hour") so every dashboard state shows up whatever the hour.

Seed users have emails @seed.example.com; `reset` removes only those users and the workspaces
they own. CLI: scripts/seed_dev.py.

The public demo (app/services/demo.py) builds the same wedding with its own people, so a change to
the wedding's tasks or texts here shows up there too.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Task, TaskPriority, TaskStatus, TeamMember, TeamRole, User, Workspace
from app.schemas.auth import RegisterIn
from app.schemas.events import EventCreate, FunctionCreate, TaskCreate
from app.services import auth, comments, events, tasks, teams, workspaces

SEED_DOMAIN = "seed.example.com"
TIMEZONE = "Asia/Kolkata"
WORKSPACE = "Sharma Weddings"

# key -> full name. Email is key@seed.example.com.
PEOPLE = {
    "priya": "Priya Sharma",  # owner of the workspace: planner on both teams
    "arjun": "Arjun Mehta",  # co-planner, Wedding Crew
    "farah": "Farah Khan",  # co-planner, Small Events
    "mohan": "Mohan Lal",  # helper on both teams
    "sunita": "Sunita Devi",
    "raju": "Raju Kumar",
    "kavita": "Kavita Singh",
    "deepak": "Deepak Yadav",
    "imran": "Imran Ali",
    "lakshmi": "Lakshmi Iyer",
    "neha": "Neha Gupta",  # asked to join the Wedding Crew, still waiting
}

WEDDING_HELPERS = ["mohan", "sunita", "raju", "kavita", "deepak"]
WEDDING_PEOPLE = {k: PEOPLE[k] for k in ("priya", "arjun", *WEDDING_HELPERS, "neha")}

# A task: (title, hours before the function starts (negative = after), est minutes, flags).
# Flags: high / urgent (priority), stuck, late (past due, still Doing), unassigned.
Spec = tuple[str, float, int | None, str]

# name, day (0 = yesterday), start, end, venue, tasks
WEDDING_FUNCTIONS: list[tuple[str, int, str, str, str, list[Spec]]] = [
    (
        "Ganesh Puja",
        0,
        "09:00",
        "11:00",
        "Sharma residence",
        [
            ("Book the pandit", 72, 30, ""),
            ("Buy puja samagri", 20, 60, ""),
            ("Confirm family arrival times", 24, 20, ""),
            ("Prepare prasad boxes", 4, 90, ""),
            ("Arrange brass diyas and oil", 5, 30, ""),
            ("Arrange marigold garlands for the puja", 3, 45, ""),
            ("Set up a small sound system", 3, 45, ""),
            ("Set up the puja corner", 2, 60, ""),
            ("Lay out floor seating", 2, 45, ""),
            ("Click family photos after the puja", -1.5, 60, "unassigned"),
            ("Pack leftover prasad for guests", -2, 30, ""),
            ("Return the hired brass items", -3, 30, "late"),
        ],
    ),
    (
        "Mehendi",
        0,
        "15:00",
        "21:00",
        "Sharma residence, terrace",
        [
            ("Book two mehendi artists", 96, 30, ""),
            ("Book the dholi", 48, 20, ""),
            ("Make the song list for dhol and dance", 24, 45, ""),
            ("Make favour bags", 12, 120, ""),
            ("Hang drapes and fairy lights on the terrace", 6, 120, ""),
            ("Set up floor cushions and bolsters", 4, 60, ""),
            ("Arrange the snacks counter", 3, 60, ""),
            ("Get the chai and coffee station ready", 2, 45, ""),
            ("Keep mehendi cones and lemon-sugar mix", 2, 20, ""),
            ("Arrange chairs for elders", 2, 30, ""),
            ("Clear the terrace after the function", -7, 60, "late"),
            ("Return the rented cushions", -16, 30, ""),
        ],
    ),
    (
        "Haldi",
        1,
        "09:00",
        "12:00",
        "Sharma residence, courtyard",
        [
            ("Book the photographer for haldi", 48, 20, ""),
            ("Buy fresh haldi paste ingredients", 18, 45, ""),
            ("Arrange yellow flower decor", 5, 120, "stuck"),
            ("Arrange breakfast for the family", 3, 90, ""),
            ("Lay plastic sheets and old towels", 2, 30, ""),
            ("Set up the haldi chowki", 2, 45, ""),
            ("Prepare a change room", 2, 30, ""),
            ("Fill water buckets and lotas", 1, 20, ""),
            ("Keep spare towels and slippers", 1, 20, ""),
            ("Play the haldi songs", 0.5, 15, ""),
            ("Clean up after the haldi", -4, 60, ""),
            ("Send haldi photos to the family group", -6, 30, "unassigned"),
        ],
    ),
    (
        "Sangeet",
        1,
        "19:00",
        "23:30",
        "Rambagh Palace lawns",
        [
            ("Confirm DJ and sound check time", 30, 30, ""),
            ("Prepare the anchor's script", 20, 60, ""),
            ("Build the dance stage", 10, 240, "high"),
            ("Rehearse the family dances", 8, 120, ""),
            ("Arrange the LED dance floor", 7, 180, ""),
            ("Set up stage lights", 6, 120, ""),
            ("Print the performance running order", 5, 30, ""),
            ("Arrange the bar counter", 4, 90, ""),
            ("Set up the dinner buffet", 3, 120, "high"),
            ("Keep a spare extension cord near the DJ", 2, 15, ""),
            ("Book cabs back for guests", 2, 30, "unassigned"),
            ("Seat elders near the stage", 1, 30, ""),
        ],
    ),
    (
        "Baraat",
        2,
        "16:00",
        "18:00",
        "Hotel Clarks to Rambagh Palace",
        [
            ("Book the ghodi", 120, 20, ""),
            ("Get the fireworks permission letter", 72, 60, "high"),
            ("Confirm the band baaja", 48, 30, "urgent"),
            ("Agree the route with hotel security", 24, 30, ""),
            ("Brief the photographer on the route", 6, 20, ""),
            ("Keep a cash envelope for the band", 4, 15, ""),
            ("Keep umbrellas in case of rain", 4, 20, "unassigned"),
            ("Arrange safa tying for the groom's side", 3, 90, ""),
            ("Arrange the baraat lights", 3, 60, ""),
            ("Arrange rose petals for the welcome", 2, 30, ""),
            ("Arrange cold drinks for the procession", 2, 45, ""),
            ("Get the welcome team ready at the gate", 1, 30, ""),
        ],
    ),
    (
        "Pheras",
        2,
        "18:30",
        "22:00",
        "Rambagh Palace mandap",
        [
            ("Print the wedding vows card", 30, 45, ""),
            ("Confirm the pandit's timing", 24, 15, ""),
            ("Set up the mandap", 8, 240, "high"),
            ("Arrange mandap flowers", 6, 180, ""),
            ("Arrange havan samagri", 6, 45, ""),
            ("Arrange ghee and havan wood", 4, 20, ""),
            ("Keep seven fresh garlands", 3, 30, ""),
            ("Keep kanyadaan items ready", 3, 30, ""),
            ("Set up live streaming for relatives abroad", 3, 90, "unassigned"),
            ("Arrange chairs for close family", 2, 45, ""),
            ("Keep a fire extinguisher near the mandap", 2, 15, "high"),
            ("Fill water for the havan", 1, 15, ""),
        ],
    ),
    (
        "Reception",
        3,
        "12:00",
        "16:00",
        "Rambagh Palace banquet hall",
        [
            ("Book the live band", 96, 30, ""),
            ("Confirm the final menu with the caterer", 48, 30, ""),
            ("Prepare the couple's entry music", 24, 30, ""),
            ("Print the seating chart", 20, 60, ""),
            ("Arrange the stage backdrop", 8, 180, ""),
            ("Set up the banquet hall tables", 6, 180, ""),
            ("Set up the photo booth", 4, 90, ""),
            ("Arrange return gifts", 3, 60, ""),
            ("Place welcome signboards", 3, 30, ""),
            ("Arrange the gift table and register", 2, 30, ""),
            ("Arrange car parking attendants", 2, 30, "unassigned"),
            ("Brief the waiters on service", 1, 30, ""),
        ],
    ),
    (
        "Vidaai",
        3,
        "17:00",
        "18:00",
        "Rambagh Palace main gate",
        [
            ("Book the car and driver", 48, 15, ""),
            ("Decorate the vidaai car", 3, 60, ""),
            ("Load the bride's luggage", 2, 45, ""),
            ("Keep rice and coins for the ritual", 1, 15, ""),
            ("Arrange tissues and water for the family", 1, 10, ""),
            ("Keep a coconut for the car", 1, 10, ""),
            ("Click the final family photo", 0.25, 20, ""),
            ("Settle pending vendor payments", -2, 90, "high"),
            ("Collect rented items from the venue", -3, 120, ""),
            ("Send thank-you messages to vendors", -24, 60, "unassigned"),
        ],
    ),
]

# Event-wide tasks timed from *now*, so every dashboard state exists whatever the hour:
# (title, hours from now or None, est minutes, status, flags)
WEDDING_NOW_TASKS: list[tuple[str, float | None, int | None, TaskStatus, str]] = [
    ("Pay the tent deposit", -3, 30, TaskStatus.IN_PROGRESS, "high"),  # late
    ("Book the guest shuttle buses", -6, 60, TaskStatus.TODO, "unassigned"),  # late, nobody
    ("Collect the DJ playlist", 1, 30, TaskStatus.TODO, ""),  # at risk: due soon, not started
    ("Confirm the hotel room list with Clarks", 0.75, 120, TaskStatus.IN_PROGRESS, ""),  # at risk
    ("Pick up the groom's sherwani from the tailor", 20, 60, TaskStatus.TODO, "urgent"),
    ("Arrange extra chairs from Gupta Tent House", 30, 45, TaskStatus.TODO, "unassigned"),
    ("Keep a backup generator on call", None, None, TaskStatus.BLOCKED, ""),  # stuck
    ("Arrange guest welcome kits", None, 120, TaskStatus.TODO, ""),
]

# Event-wide planning done long before: (title, days before the wedding starts)
WEDDING_EARLY_TASKS = [
    ("Book hotel rooms for guests", 14),
    ("Finalise the guest list", 10),
    ("Send the e-invites", 7),
    ("Set up the wedding WhatsApp group", 6),
    ("Make a vendor contact sheet", 5),
    ("Pack the emergency kit (first aid, safety pins, chargers)", 1),
]

DINNER_TASKS: list[Spec] = [
    ("Book the caterer", 120, 30, ""),
    ("Book a violinist", 96, 20, ""),
    ("Order the anniversary cake", 72, 20, "high"),
    ("Confirm the guest count", 48, 20, ""),
    ("Make a photo slideshow", 48, 180, ""),
    ("Plan the surprise toast", 30, 30, "unassigned"),
    ("Print table name cards", 24, 60, ""),
    ("Arrange return gifts", 24, 60, ""),
    ("Arrange table flowers", 6, 90, ""),
    ("Arrange chairs and tables", 6, 120, ""),
    ("Set up fairy lights in the garden", 5, 120, ""),
    ("Arrange a small sound system", 4, 45, ""),
]

# (task title, author, text): a short thread on the stuck and the late tasks. "assignee" means
# whoever the task is given to (members can only comment on their own tasks).
COMMENTS = [
    (
        "Arrange yellow flower decor",
        "assignee",
        "The florist's van broke down. Waiting for another.",
    ),
    (
        "Arrange yellow flower decor",
        "arjun",
        "Call Sharma Florists as a backup. Number is in the group.",
    ),
    ("Pay the tent deposit", "priya", "Bank transfer is pending approval. Will finish by noon."),
    ("Keep a backup generator on call", "assignee", "Two suppliers said no. Trying a third one."),
]


@dataclass
class SeedResult:
    users: dict[str, str] = field(default_factory=dict)  # key -> email
    tasks: int = 0
    functions: int = 0
    events: int = 0


def email(key: str) -> str:
    return f"{key}@{SEED_DOMAIN}"


async def already_seeded(session: AsyncSession) -> bool:
    return bool(await session.scalar(select(User.id).where(User.email == email("priya"))))


async def reset(session: AsyncSession) -> int:
    """Delete the seed workspaces (teams, events, tasks cascade) and seed users. Returns users
    removed. Raw deletes on purpose: this is dev tooling tearing down its own data."""
    seed_users = select(User.id).where(User.email.like(f"%@{SEED_DOMAIN}"))
    await session.execute(delete(Workspace).where(Workspace.owner_id.in_(seed_users)))
    removed = await session.execute(delete(User).where(User.email.like(f"%@{SEED_DOMAIN}")))
    await session.commit()
    return removed.rowcount


def _priority(flags: str) -> TaskPriority:
    if "urgent" in flags:
        return TaskPriority.URGENT
    if "high" in flags:
        return TaskPriority.HIGH
    return TaskPriority.MEDIUM


def _status(due_utc: datetime | None, now: datetime, flags: str, index: int) -> TaskStatus:
    """Past due: Done, unless flagged late (still Doing). Due within 6 h: every other one is
    being worked on. Otherwise To do."""
    if "stuck" in flags:
        return TaskStatus.BLOCKED
    if due_utc is None:
        return TaskStatus.TODO
    if due_utc <= now:
        return TaskStatus.IN_PROGRESS if "late" in flags else TaskStatus.DONE
    if due_utc - now <= timedelta(hours=6) and index % 2 == 0:
        return TaskStatus.IN_PROGRESS
    return TaskStatus.TODO


class Seeder:
    def __init__(self, session: AsyncSession, now: datetime, users: dict[str, User] | None = None):
        self.session = session
        self.now = now
        self.tz = ZoneInfo(TIMEZONE)
        self.users: dict[str, User] = users or {}
        self.result = SeedResult()
        self.task_ids: dict[str, uuid.UUID] = {}

    def local(self, day: date, hhmm: str) -> datetime:
        """A wall-clock time at the venue, as a naive datetime (services read it in the event's
        timezone, like a planner typing "18:00")."""
        return datetime.combine(day, time.fromisoformat(hhmm))

    def to_utc(self, naive_local: datetime) -> datetime:
        return naive_local.replace(tzinfo=self.tz).astimezone(UTC)

    async def people(self, password: str) -> None:
        for key, name in PEOPLE.items():
            user = await auth.register_user(
                self.session, RegisterIn(email=email(key), password=password, full_name=name)
            )
            self.users[key] = user
            self.result.users[key] = user.email

    async def team(
        self,
        workspace_id: uuid.UUID,
        name: str,
        planner: str,
        helpers: list[str],
        pending: tuple[str, ...] = (),
    ) -> uuid.UUID:
        owner = self.users["priya"]
        access = await workspaces.create_team(self.session, owner, workspace_id, name)
        team_id, code = access.team.id, access.team.join_code
        for key in [planner, *helpers, *pending]:
            await teams.join_team(self.session, self.users[key], code)
        rows = await self.session.execute(
            select(TeamMember.id, TeamMember.user_id).where(TeamMember.team_id == team_id)
        )
        membership = {user_id: member_id for member_id, user_id in rows}
        for key in [planner, *helpers]:
            await teams.approve_member(self.session, owner, team_id, membership[self.users[key].id])
        await teams.change_role(
            self.session, owner, team_id, membership[self.users[planner].id], TeamRole.PLANNER
        )
        return team_id

    async def task(
        self,
        planner: User,
        event_id: uuid.UUID,
        *,
        title: str,
        function_id: uuid.UUID | None,
        assignee: User | None,
        due_local: datetime | None,
        est: int | None,
        flags: str,
        status: TaskStatus,
    ) -> None:
        created = await tasks.create_task(
            self.session,
            planner,
            event_id,
            TaskCreate(
                title=title,
                function_id=function_id,
                assignee_id=assignee.id if assignee else None,
                priority=_priority(flags),
                due_at=due_local,
                est_minutes=est,
            ),
        )
        self.task_ids[title] = created.id
        self.result.tasks += 1
        if status != TaskStatus.TODO:
            # The helper reports their own progress, as they would on their phone.
            await tasks.update_task(
                self.session, assignee or planner, created.id, {"status": status}
            )

    async def wedding_team(self, workspace_id: uuid.UUID) -> None:
        team_id = await self.team(
            workspace_id,
            "Wedding Crew",
            planner="arjun",
            helpers=WEDDING_HELPERS,
            pending=("neha",),
        )
        await self.wedding(team_id, WEDDING_HELPERS)

    async def wedding(self, team_id: uuid.UUID, helpers: list[str]) -> None:
        planner = self.users["arjun"]
        today = self.now.astimezone(self.tz).date()
        start = today - timedelta(days=1)
        event = await events.create_event(
            self.session,
            planner,
            team_id,
            EventCreate(
                name="Sharma–Kapoor Wedding",
                timezone=TIMEZONE,
                starts_on=start,
                ends_on=start + timedelta(days=3),
            ),
        )
        self.result.events += 1
        crew = [self.users[k] for k in helpers]
        index = 0
        for name, day, begins, ends, venue, specs in WEDDING_FUNCTIONS:
            day_date = start + timedelta(days=day)
            starts_at = self.local(day_date, begins)
            ends_at = self.local(day_date, ends)
            function = await events.create_function(
                self.session,
                planner,
                event.id,
                FunctionCreate(name=name, venue=venue, start_at=starts_at, end_at=ends_at),
            )
            self.result.functions += 1
            for title, hours_before, est, flags in specs:
                due = starts_at - timedelta(hours=hours_before)
                await self.task(
                    planner,
                    event.id,
                    title=title,
                    function_id=function.id,
                    assignee=None if "unassigned" in flags else crew[index % len(crew)],
                    due_local=due,
                    est=est,
                    flags=flags,
                    status=_status(self.to_utc(due), self.now, flags, index),
                )
                index += 1

        local_now = self.now.astimezone(self.tz).replace(tzinfo=None, second=0, microsecond=0)
        for title, days_before in WEDDING_EARLY_TASKS:
            due = self.local(start - timedelta(days=days_before), "18:00")
            await self.task(
                planner,
                event.id,
                title=title,
                function_id=None,
                assignee=crew[index % len(crew)],
                due_local=due,
                est=60,
                flags="",
                status=TaskStatus.DONE,
            )
            index += 1
        for title, hours, est, status, flags in WEDDING_NOW_TASKS:
            await self.task(
                planner,
                event.id,
                title=title,
                function_id=None,
                assignee=None if "unassigned" in flags else crew[index % len(crew)],
                due_local=None if hours is None else local_now + timedelta(hours=hours),
                est=est,
                flags=flags,
                status=status,
            )
            index += 1

    async def dinner(self, team_id: uuid.UUID, helpers: list[str]) -> None:
        planner = self.users["farah"]
        day = self.now.astimezone(self.tz).date() + timedelta(days=6)
        event = await events.create_event(
            self.session,
            planner,
            team_id,
            EventCreate(
                name="Mehta Anniversary Dinner", timezone=TIMEZONE, starts_on=day, ends_on=day
            ),
        )
        self.result.events += 1
        starts_at = self.local(day, "19:30")
        function = await events.create_function(
            self.session,
            planner,
            event.id,
            FunctionCreate(
                name="Dinner",
                venue="Mehta residence garden",
                start_at=starts_at,
                end_at=self.local(day, "23:00"),
            ),
        )
        self.result.functions += 1
        crew = [self.users[k] for k in helpers]
        for index, (title, hours_before, est, flags) in enumerate(DINNER_TASKS):
            due = starts_at - timedelta(hours=hours_before)
            await self.task(
                planner,
                event.id,
                title=title,
                function_id=function.id,
                assignee=None if "unassigned" in flags else crew[index % len(crew)],
                due_local=due,
                est=est,
                flags=flags,
                status=_status(self.to_utc(due), self.now, flags, index),
            )

    async def comments(self) -> None:
        for title, author, body in COMMENTS:
            task = await self.session.get(Task, self.task_ids[title])
            if author == "assignee":
                user = await self.session.get(User, task.assignee_id)
            else:
                user = self.users[author]
            await comments.add_comment(self.session, user, task.id, body)


async def seed(session: AsyncSession, password: str, now: datetime | None = None) -> SeedResult:
    """Build the seed world. Call `reset` first if it already exists."""
    seeder = Seeder(session, now or datetime.now(UTC))
    await seeder.people(password)
    workspace = await workspaces.create_workspace(session, seeder.users["priya"], WORKSPACE)
    await seeder.wedding_team(workspace.id)
    small_events = await seeder.team(
        workspace.id, "Small Events", planner="farah", helpers=["mohan", "imran", "lakshmi"]
    )
    await seeder.dinner(small_events, ["mohan", "imran", "lakshmi"])
    await seeder.comments()
    return seeder.result
