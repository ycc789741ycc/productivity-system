import { describe, expect, it } from "vitest";

import { getGotItRate, getTagDisplayName, getTagHighlights, UNTAGGED } from "./statsSummary";
import type { TagStats } from "./types";

function tag(name: string, total: number, gotIt: number, streak: number): TagStats {
  return { tag: name, days: [], total_reviews: total, got_it_count: gotIt, streak };
}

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

describe("getTagHighlights", () => {
  it("picks the longest streak, busiest and weakest topic", () => {
    const h = getTagHighlights([
      tag("postgres", 58, 51, 9),
      tag("japanese", 51, 38, 6),
      tag(UNTAGGED, 4, 4, 0),
    ]);
    expect(h.topicCount).toBe(3);
    expect(h.longestStreak).toEqual({ tag: "postgres", streak: 9 });
    expect(h.busiest).toEqual({ tag: "postgres", reviews: 58 });
    expect(h.weakest).toEqual({ tag: "japanese", rate: 75 });
  });

  it("returns empty highlights when nothing was reviewed", () => {
    expect(getTagHighlights([tag("react", 0, 0, 0)])).toEqual({
      topicCount: 0,
      longestStreak: null,
      busiest: null,
      weakest: null,
    });
  });
});
