import { describe, expect, it } from "vitest";

import { nextBefore, olderPagesFirst } from "./paging";

const at = (t: string) => ({ t });

describe("nextBefore", () => {
  it("is the oldest entry's time when the page was full", () => {
    expect(nextBefore([at("3"), at("2")], 2, (e) => e.t)).toBe("2"); // newest first
    expect(nextBefore([at("2"), at("3")], 2, (e) => e.t, "first")).toBe("2"); // oldest first
  });

  it("stops after a short page", () => {
    expect(nextBefore([at("3")], 2, (e) => e.t)).toBeUndefined();
    expect(nextBefore([], 2, (e: { t: string }) => e.t)).toBeUndefined();
  });

  it("stops when the oldest entry has no time", () => {
    expect(nextBefore([at("3"), { t: null }], 2, (e) => e.t)).toBeUndefined();
  });
});

describe("olderPagesFirst", () => {
  it("puts earlier pages in front, keeping each page's order", () => {
    expect(olderPagesFirst([["d", "e"], ["b", "c"], ["a"]])).toEqual(["a", "b", "c", "d", "e"]);
  });
});
