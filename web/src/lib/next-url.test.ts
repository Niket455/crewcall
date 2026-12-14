import { describe, expect, it } from "vitest";

import { safeNextPath } from "./next-url";

describe("safeNextPath", () => {
  it("returns a path on this site", () => {
    expect(safeNextPath("?next=%2Fjoin%2FABCD1234")).toBe("/join/ABCD1234");
  });

  it.each(["", "?next=", "?next=https://evil.com", "?next=//evil.com", "?next=/%5Cevil.com"])(
    "falls back to / for %j (no open redirect)",
    (search) => {
      expect(safeNextPath(search)).toBe("/");
    },
  );
});
