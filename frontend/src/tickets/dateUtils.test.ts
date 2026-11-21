import { describe, expect, it } from "vitest";

import {
  countDueWithin,
  formatShortDate,
  fromDateInputValue,
  isPastDue,
  toDateInputValue,
} from "./dateUtils";

const NOW = new Date("2026-11-21T12:00:00Z");

describe("isPastDue", () => {
  it("flags an unresolved ticket whose due date has passed", () => {
    expect(isPastDue("2026-11-20T00:00:00Z", false, NOW)).toBe(true);
  });

  it("ignores resolved tickets, future dates and missing dates", () => {
    expect(isPastDue("2026-11-20T00:00:00Z", true, NOW)).toBe(false);
    expect(isPastDue("2026-11-22T00:00:00Z", false, NOW)).toBe(false);
    expect(isPastDue(null, false, NOW)).toBe(false);
    expect(isPastDue("not a date", false, NOW)).toBe(false);
  });
});

describe("formatShortDate", () => {
  it("renders the UTC calendar day so midnight-anchored dates don't shift", () => {
    expect(formatShortDate("2026-11-28T00:00:00Z")).toMatch(/28/);
  });
});

describe("date input round trip", () => {
  it("anchors YYYY-MM-DD to UTC midnight and back", () => {
    expect(fromDateInputValue("2026-11-28")).toBe("2026-11-28T00:00:00Z");
    expect(toDateInputValue("2026-11-28T00:00:00Z")).toBe("2026-11-28");
    expect(fromDateInputValue("")).toBeNull();
  });
});

describe("countDueWithin", () => {
  it("counts unresolved tickets due in the window, overdue included", () => {
    const tickets = [
      { due_at: "2026-11-19T00:00:00Z", resolved_at: null }, // overdue
      { due_at: "2026-11-27T00:00:00Z", resolved_at: null }, // in 6 days
      { due_at: "2026-12-05T00:00:00Z", resolved_at: null }, // too far
      { due_at: "2026-11-22T00:00:00Z", resolved_at: "2026-11-21T00:00:00Z" }, // resolved
      { due_at: null, resolved_at: null },
    ];
    expect(countDueWithin(tickets, 7, NOW)).toBe(2);
  });
});
