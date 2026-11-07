import { describe, expect, it } from "vitest";

import { getOverdueLabel } from "./overdue";

const NOW = new Date("2026-11-08T12:00:00Z");

describe("getOverdueLabel", () => {
  it("returns null for an unscheduled card", () => {
    expect(getOverdueLabel(null, NOW)).toBeNull();
  });

  it("returns null when the card is not yet due", () => {
    expect(getOverdueLabel("2026-11-08T12:00:30Z", NOW)).toBeNull();
  });

  it("says due now for under a minute", () => {
    expect(getOverdueLabel("2026-11-08T12:00:00Z", NOW)).toBe("Due now");
    expect(getOverdueLabel("2026-11-08T11:59:01Z", NOW)).toBe("Due now");
  });

  it("uses minutes under an hour", () => {
    expect(getOverdueLabel("2026-11-08T11:35:00Z", NOW)).toBe("Overdue by 25m");
  });

  it("uses hours under a day", () => {
    expect(getOverdueLabel("2026-11-08T08:59:00Z", NOW)).toBe("Overdue by 3h");
  });

  it("uses days from a day on", () => {
    expect(getOverdueLabel("2026-11-06T11:00:00Z", NOW)).toBe("Overdue by 2d");
  });
});
