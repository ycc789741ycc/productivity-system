import { describe, expect, it } from "vitest";

import { getTicketOptions } from "./linkedTo";

describe("getTicketOptions", () => {
  it("orders tickets as a tree, roots first and alphabetical", () => {
    const options = getTicketOptions([
      { id: "c", title: "Measure", parent_id: "b" },
      { id: "b", title: "Stats query", parent_id: "a" },
      { id: "a", title: "Performance pass", parent_id: null },
      { id: "d", title: "Billing", parent_id: null },
      { id: "e", title: "Orphan", parent_id: "missing" },
    ]);

    expect(options.map((o) => [o.label, o.depth])).toEqual([
      ["Billing", 0],
      ["Orphan", 0],
      ["Performance pass", 0],
      ["Stats query", 1],
      ["Measure", 2],
    ]);
  });
});
