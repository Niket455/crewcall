import { expect, test } from "@playwright/test";

import {
  addTaskForMohan,
  ARJUN,
  DEV_INTERNAL_SECRET,
  MOHAN,
  signIn,
  taskCard,
  uniqueTitle,
  wedding,
} from "./support";

/**
 * Six paths real people walk every day. Few on purpose: each one checks a whole screen end to
 * end (web build -> /api proxy -> FastAPI -> Postgres, and back over the WebSocket), and every
 * extra test is one more chance of a flaky deploy gate. Details live in the unit tests.
 */

test("a helper starts a task on My tasks and undoes it", async ({ page, request }) => {
  const title = uniqueTitle("Iron the tablecloths");
  await addTaskForMohan(request, await wedding(request), title, 72);

  await signIn(page, MOHAN);
  const card = taskCard(page, title);
  await card.getByRole("button", { name: "Start" }).click();
  await expect(card.getByText("Doing", { exact: true })).toBeVisible();
  await expect(card.getByRole("button", { name: "Done" })).toBeVisible();

  await page.getByRole("button", { name: "Undo" }).click();
  await expect(card.getByText("To do", { exact: true })).toBeVisible();

  // Saved, not only shown: a fresh page load still says To do.
  await page.reload();
  await expect(taskCard(page, title).getByRole("button", { name: "Start" })).toBeVisible();
});

test("a planner adds a task and gives it to a helper", async ({ page, request }) => {
  const { eventName } = await wedding(request);
  const title = uniqueTitle("Count the chairs");

  await signIn(page, ARJUN);
  await page.getByRole("link", { name: /^Wedding Crew/ }).click();
  // The event's card, not a "Needs you now" row (those name the event too).
  await page.getByRole("article", { name: eventName }).getByRole("link").first().click();
  await page
    .getByRole("navigation", { name: "Event sections" })
    .getByRole("button", { name: "Tasks" })
    .click();
  await page.getByRole("button", { name: "Add task" }).click();

  const drawer = page.getByRole("dialog");
  await drawer.getByLabel("What needs doing?").fill(title);
  await drawer.getByLabel("Who does it?").selectOption({ label: MOHAN.name });
  await drawer.getByRole("button", { name: "Add task" }).click();
  // The drawer stays open on the new task; Escape closes it like Back would.
  await expect(drawer.getByRole("heading", { name: title })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();

  const card = taskCard(page, title);
  await expect(card).toBeVisible();
  await expect(card.getByText(MOHAN.name)).toBeVisible();
});

test("a reminder shows as a red count and opens the task", async ({ page, request }) => {
  const title = uniqueTitle("Collect the garlands");
  await addTaskForMohan(request, await wedding(request), title, 1); // due within 2 hours

  // What pg_cron does every minute in production.
  const scan = await request.post("/api/internal/scan", {
    headers: { "X-Internal-Secret": DEV_INTERNAL_SECRET },
  });
  expect(scan.ok(), "scan ran").toBeTruthy();

  await signIn(page, MOHAN);
  const bell = page.getByRole("link", { name: /^Alerts, \d+ new$/ });
  await expect(bell).toBeVisible();
  await bell.click();

  await page.getByRole("link", { name: new RegExp(title) }).click();
  await expect(page).toHaveURL(/\/events\/.+task=/);
  await expect(page.getByRole("dialog").getByRole("heading", { name: title })).toBeVisible();
});

test("a helper sees a planner's change without reloading", async ({ browser, request }) => {
  const w = await wedding(request);
  const title = uniqueTitle("Book the dhol player");
  const taskId = await addTaskForMohan(request, w, title, 72);

  // Two people, two separate browsers' worth of cookies.
  const helper = await (await browser.newContext()).newPage();
  const planner = await (await browser.newContext()).newPage();

  const socket = helper.waitForEvent("websocket", (ws) => ws.url().endsWith("/ws"));
  await signIn(helper, MOHAN);
  await socket; // the live connection is open
  const card = taskCard(helper, title);
  await expect(card.getByText("To do", { exact: true })).toBeVisible();
  let loads = 0;
  helper.on("load", () => loads++);

  await signIn(planner, ARJUN);
  await planner.goto(`/events/${w.eventId}?view=tasks&task=${taskId}`);
  await planner
    .getByRole("dialog")
    .getByRole("group", { name: "Where is it now?" })
    .getByRole("button", { name: "Stuck" })
    .click();
  await expect(planner.getByRole("button", { name: "Stuck", pressed: true })).toBeVisible();

  // Polling would take 60 s or more; the expect gives up after 10 s, so only the WebSocket hint
  // can make this pass.
  await expect(card.getByText("Stuck", { exact: true })).toBeVisible();
  expect(loads, "the helper's page was not reloaded").toBe(0);

  await helper.context().close();
  await planner.context().close();
});

test("a planner drags a card to another column on the wide board", async ({ page, request }) => {
  test.skip(test.info().project.name !== "desktop", "phones keep the buttons; no drag there");
  const w = await wedding(request);
  const title = uniqueTitle("Hang the marigold strings");
  await addTaskForMohan(request, w, title, 72);

  await signIn(page, ARJUN);
  await page.goto(`/events/${w.eventId}?view=tasks`);
  // Only Mohan's whole-event tasks, so the card and both columns fit on the screen.
  await page.getByLabel("Part of the event").selectOption({ label: "Whole event" });
  await page.getByLabel("Person").selectOption({ label: MOHAN.name });

  const column = (name: string) => page.getByRole("region", { name, exact: true });
  const card = taskCard(page, title);
  await expect(column("To do").getByRole("button", { name: title })).toBeVisible();

  // A real mouse drag: press, move in steps (dnd-kit starts after 8 px), release over Doing.
  // Columns are as tall as the board, so straight across at the card's height is in Doing.
  await card.scrollIntoViewIfNeeded();
  const from = (await card.boundingBox())!;
  const to = (await column("Doing").boundingBox())!;
  const y = from.y + 20;
  await page.mouse.move(from.x + from.width / 2, y);
  await page.mouse.down();
  await page.mouse.move(to.x + to.width / 2, y, { steps: 15 });
  await page.mouse.up();

  await expect(column("Doing").getByRole("button", { name: title })).toBeVisible();
  // The same change as the buttons (Undo is tested there): its toast, and it's saved.
  await expect(page.getByText(`“${title}” is now Doing`)).toBeVisible();
  await page.reload();
  await expect(column("Doing").getByRole("button", { name: title })).toBeVisible();
});

test("a wrong address shows the not-found page", async ({ page }) => {
  const response = await page.goto("/no-such-page-here");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "We couldn't find that page" })).toBeVisible();
  await page.getByRole("link", { name: "Go to my tasks" }).click();
  await expect(page).toHaveURL(/\/(login)?(\?.*)?$/); // home, or login when signed out
});
