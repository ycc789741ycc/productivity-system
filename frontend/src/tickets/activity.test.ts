import { describe, expect, it } from "vitest";

import { getActivityItems, isEdited } from "./activity";
import type { TicketComment, TicketEvent } from "./types";

function comment(id: string, at: string, updated = at): TicketComment {
  return { id, ticket_id: "t", body: id, created_at: at, updated_at: updated };
}

function event(id: string, at: string): TicketEvent {
  return {
    id,
    kind: "status_changed",
    from_status: "Open",
    to_status: "Doing",
    changes: null,
    created_at: at,
  };
}

const COMMENTS = [comment("c2", "2026-11-21T14:00:00Z"), comment("c1", "2026-11-20T09:00:00Z")];
const EVENTS = [event("e1", "2026-11-21T10:00:00+00:00")];

describe("getActivityItems", () => {
  it("merges comments and history newest first", () => {
    const ids = getActivityItems(COMMENTS, EVENTS, "all").map((i) => i.id);
    expect(ids).toEqual(["c-c2", "e-e1", "c-c1"]);
  });

  it("keeps only the kind the filter asks for", () => {
    expect(getActivityItems(COMMENTS, EVENTS, "comments").map((i) => i.kind)).toEqual([
      "comment",
      "comment",
    ]);
    expect(getActivityItems(COMMENTS, EVENTS, "history").map((i) => i.id)).toEqual(["e-e1"]);
  });
});

describe("isEdited", () => {
  it("is true only when the comment changed after it was posted", () => {
    expect(isEdited(comment("a", "2026-11-20T09:00:00Z"))).toBe(false);
    expect(isEdited(comment("a", "2026-11-20T09:00:00Z", "2026-11-20T09:05:00Z"))).toBe(true);
  });
});
