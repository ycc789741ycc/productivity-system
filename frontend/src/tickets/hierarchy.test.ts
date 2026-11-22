import { describe, expect, it } from "vitest";

import { summarizeHierarchy } from "./hierarchy";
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
    ...o,
  };
}

describe("summarizeHierarchy", () => {
  it("maps children to their parent's title and counts resolved children", () => {
    const { parentTitles, subtasks } = summarizeHierarchy([
      ticket({ id: "p", title: "Parent" }),
      ticket({ id: "a", title: "A", parent_id: "p", status: "Done" }),
      ticket({ id: "b", title: "B", parent_id: "p", status: "Failed" }),
      ticket({ id: "c", title: "C", parent_id: "p", status: "Doing" }),
    ]);
    expect(parentTitles.get("a")).toBe("Parent");
    expect(parentTitles.has("p")).toBe(false);
    expect(subtasks.get("p")).toEqual({ done: 2, total: 3 });
  });

  it("ignores parents that are not in the loaded set", () => {
    const { parentTitles, subtasks } = summarizeHierarchy([
      ticket({ id: "a", title: "A", parent_id: "missing" }),
    ]);
    expect(parentTitles.size).toBe(0);
    expect(subtasks.size).toBe(0);
  });
});
