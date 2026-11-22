import { describe, expect, it } from "vitest";

import { describeTicketEvent } from "./history";
import type { TicketEvent } from "./types";

const titles = new Map([["p1", "Flashcard v2"]]);

function event(o: Partial<TicketEvent>): TicketEvent {
  return {
    id: "e",
    kind: "created",
    from_status: null,
    to_status: null,
    changes: null,
    created_at: "2026-11-18T17:38:00Z",
    ...o,
  };
}

describe("describeTicketEvent", () => {
  it("names the parent a ticket was created under", () => {
    expect(
      describeTicketEvent(event({ changes: { parent_id: { from: null, to: "p1" } } }), titles),
    ).toBe("Created under Flashcard v2");
    expect(describeTicketEvent(event({}), titles)).toBe("Created");
  });

  it("shows status moves with both ends", () => {
    expect(
      describeTicketEvent(
        event({ kind: "status_changed", from_status: "Open", to_status: "Doing" }),
        titles,
      ),
    ).toBe("Moved Open → Doing");
  });

  it("joins several field edits into one line", () => {
    const text = describeTicketEvent(
      event({
        kind: "updated",
        changes: {
          title: { from: null, to: null },
          priority: { from: "Medium", to: "High" },
          due_at: { from: null, to: "2026-11-20T00:00:00+00:00" },
          parent_id: { from: "p1", to: null },
        },
      }),
      titles,
    );
    expect(text).toMatch(
      /^Renamed · Priority Medium → High · Due date set to .*20.* · Made a top-level ticket$/,
    );
  });

  it("falls back when the parent isn't loaded", () => {
    expect(
      describeTicketEvent(
        event({ kind: "updated", changes: { parent_id: { from: null, to: "gone" } } }),
        titles,
      ),
    ).toBe("Moved under another ticket");
  });
});

describe("sprint moves", () => {
  it("reads as planning or returning to the backlog", () => {
    const event = (to: string | null) =>
      ({
        id: "e",
        kind: "updated",
        from_status: null,
        to_status: null,
        changes: { sprint_id: { from: to ? null : "s1", to } },
        created_at: "2026-11-22T00:00:00Z",
      }) as const;
    expect(describeTicketEvent(event("s1"), new Map())).toBe("Planned into a sprint");
    expect(describeTicketEvent(event(null), new Map())).toBe("Moved back to the backlog");
  });
});
