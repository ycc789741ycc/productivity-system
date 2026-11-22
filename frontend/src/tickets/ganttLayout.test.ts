import { describe, expect, it } from "vitest";

import { getTimelineRange, spanOf } from "./ganttLayout";
import type { Ticket } from "./types";

function ticket(o: Partial<Ticket>): Ticket {
  return {
    id: "t",
    title: "t",
    description: null,
    status: "Open",
    priority: "Medium",
    parent_id: null,
    start_at: "2026-11-17T09:00:00Z",
    due_at: null,
    created_at: "2026-11-17T00:00:00Z",
    updated_at: "2026-11-17T00:00:00Z",
    resolved_at: null,
    archived_at: null,
    estimate_minutes: null,
    sprint_id: null,
    rank: 0,
    comment_count: 0,
    ...o,
  };
}

describe("spanOf", () => {
  it("gives a ticket without a due date a one-week bar", () => {
    const s = spanOf(ticket({}));
    expect(s.end - s.start).toBe(7 * 86_400_000);
  });
});

describe("getTimelineRange", () => {
  it("is null without tickets", () => {
    expect(getTimelineRange([])).toBeNull();
  });

  it("spans whole UTC days from the earliest start to the latest end", () => {
    const range = getTimelineRange([
      ticket({ start_at: "2026-11-17T09:00:00Z", due_at: "2026-11-20T00:00:00Z" }),
      ticket({ start_at: "2026-11-25T00:00:00Z", due_at: "2026-12-14T12:00:00Z" }),
    ]);
    expect(range).not.toBeNull();
    expect(new Date(range!.start).toISOString()).toBe("2026-11-17T00:00:00.000Z");
    expect(new Date(range!.end).toISOString()).toBe("2026-12-15T00:00:00.000Z");
    expect(range!.days).toBe(28);
  });
});
