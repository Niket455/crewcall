import { describe, expect, it } from "vitest";

import { activitySentence, nextStep, statusChangedText } from "./task-words";

const names: Record<string, string> = { "u-ravi": "Ravi", "u-meera": "Meera" };
const nameOf = (id: string) => names[id];
const say = (action: string, details: Record<string, unknown> = {}, actor_name: string | null = "Asha") =>
  activitySentence({ action, actor_name, details }, nameOf);

describe("nextStep", () => {
  it("offers the obvious next step, and none once done", () => {
    expect(nextStep("todo")).toEqual({ label: "Start", to: "in_progress" });
    expect(nextStep("in_progress")).toEqual({ label: "Done", to: "done" });
    expect(nextStep("blocked")).toEqual({ label: "Start again", to: "in_progress" });
    expect(nextStep("done")).toBeNull();
  });
});

describe("plain words", () => {
  it("names the new status in the toast", () => {
    expect(statusChangedText("Book the DJ", "blocked")).toBe("“Book the DJ” is now Stuck");
  });

  it("turns history entries into sentences", () => {
    expect(say("task.created")).toBe("Asha added this task");
    expect(say("task.status_changed", { from: "todo", to: "done" })).toBe("Asha marked it Done");
    expect(say("task.status_changed", { from: "done", to: "todo" })).toBe(
      "Asha moved it back to To do",
    );
    expect(say("task.assigned", { from: null, to: "u-ravi" })).toBe("Asha gave it to Ravi");
    expect(say("task.assigned", { from: "u-ravi", to: null })).toBe("Asha took it off Ravi");
    expect(say("task.assigned", { from: null, to: "u-gone" })).toBe(
      "Asha gave it to someone who has left",
    );
    expect(say("comment.added")).toBe("Asha wrote a comment");
  });

  it("lists changed fields in words, never field names", () => {
    const changes = { due_at: { from: null, to: "x" }, description: { from: "…", to: "…" } };
    expect(say("task.updated", { changes })).toBe("Asha changed the due time and the notes");
  });

  it("copes with a deleted account and unknown actions", () => {
    expect(say("task.created", {}, null)).toBe("Someone added this task");
    expect(say("task.something_new")).toBe("Asha made a change");
  });
});
