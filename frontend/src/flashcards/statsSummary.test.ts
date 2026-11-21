import { describe, expect, it } from "vitest";

import { getDailySeries, getGotItRate, getTagDisplayName, UNTAGGED } from "./statsSummary";

describe("getGotItRate", () => {
  it("rounds to a whole percent and is 0 without reviews", () => {
    expect(getGotItRate({ total_reviews: 3, got_it_count: 2 })).toBe(67);
    expect(getGotItRate({ total_reviews: 0, got_it_count: 0 })).toBe(0);
  });
});

describe("getTagDisplayName", () => {
  it("renames the untagged bucket", () => {
    expect(getTagDisplayName(UNTAGGED)).toBe("Untagged");
    expect(getTagDisplayName("postgres")).toBe("postgres");
  });
});

describe("getDailySeries", () => {
  it("zero-fills the window in UTC, oldest first", () => {
    const series = getDailySeries(
      [{ date: "2026-11-20", total_reviews: 5, got_it_count: 4, forgot_count: 1 }],
      3,
      new Date("2026-11-21T23:30:00Z"),
    );
    expect(series.map((d) => d.date)).toEqual(["2026-11-19", "2026-11-20", "2026-11-21"]);
    expect(series.map((d) => d.total_reviews)).toEqual([0, 5, 0]);
  });
});
