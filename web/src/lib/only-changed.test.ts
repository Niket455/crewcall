import { expect, it } from "vitest";

import { onlyChanged } from "./only-changed";

it("keeps only what differs, including values set to null", () => {
  const before = { name: "Sangeet", venue: "Lawns" as string | null, start_at: "2027-02-14T18:00" };
  expect(onlyChanged(before, { ...before })).toEqual({});
  expect(onlyChanged(before, { ...before, name: "Sangeet night", venue: null })).toEqual({
    name: "Sangeet night",
    venue: null,
  });
});
