import { describe, expect, it } from "vitest";

import { formatLineage, summarizeHierarchy } from "./hierarchy";
import type { Ticket } from "./types";

function ticket(o: Partial<Ticket> & Pick<Ticket, "id" | "title">): Ticket {
  return {
    description: null,
    status: "Open",
    priority: "Medium",
    parent_id: null,
    start_at: "2026-05-01T00:00:00Z",
    due_at: null,
    created_at: "2026-05-01T00:00:00Z",
    updated_at: "2026-05-01T00:00:00Z",
    resolved_at: null,
    archived_at: null,
    estimate_minutes: null,
    sprint_id: null,
    rank: 0,
    comment_count: 0,
    ...o,
  };
}

describe("summarizeHierarchy", () => {
  it("maps children to their parent's title and counts resolved children", () => {
    const { lineages, subtasks } = summarizeHierarchy([
      ticket({ id: "p", title: "Parent" }),
      ticket({ id: "a", title: "A", parent_id: "p", status: "Done" }),
      ticket({ id: "b", title: "B", parent_id: "p", status: "Failed" }),
      ticket({ id: "c", title: "C", parent_id: "p", status: "Doing" }),
    ]);
    expect(lineages.get("a")).toEqual(["Parent"]);
    expect(lineages.has("p")).toBe(false);
    expect(subtasks.get("p")).toEqual({ done: 2, total: 3 });
  });

  it("ignores parents that are not in the loaded set", () => {
    const { lineages, subtasks } = summarizeHierarchy([
      ticket({ id: "a", title: "A", parent_id: "missing" }),
    ]);
    expect(lineages.size).toBe(0);
    expect(subtasks.size).toBe(0);
  });

  it("walks the whole chain root first, stopping at a parent outside the set", () => {
    const { lineages } = summarizeHierarchy([
      ticket({ id: "r", title: "Root", parent_id: "missing" }),
      ticket({ id: "m", title: "Mid", parent_id: "r" }),
      ticket({ id: "l", title: "Leaf", parent_id: "m" }),
    ]);
    expect(lineages.get("l")).toEqual(["Root", "Mid"]);
    expect(lineages.get("m")).toEqual(["Root"]);
    expect(lineages.has("r")).toBe(false);
  });

  it("stops on a cycle instead of looping", () => {
    const { lineages } = summarizeHierarchy([
      ticket({ id: "a", title: "A", parent_id: "b" }),
      ticket({ id: "b", title: "B", parent_id: "a" }),
    ]);
    expect(lineages.get("a")).toEqual(["B"]);
  });
});

describe("formatLineage", () => {
  it("shows up to two titles and elides the middle of longer chains", () => {
    expect(formatLineage(["P"])).toBe("P");
    expect(formatLineage(["R", "P"])).toBe("R › P");
    expect(formatLineage(["R", "A", "B", "P"])).toBe("R › … › P");
  });
});
