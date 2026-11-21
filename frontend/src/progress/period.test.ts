import { describe, expect, it } from "vitest";

import { getPeriod, getPeriodDays, getRelativeName } from "./period";

// Saturday, Nov 21 2026, mid-afternoon local time.
const NOW = new Date(2026, 10, 21, 15, 30);

describe("getPeriod", () => {
  it("starts the week on the Monday before, at local midnight", () => {
    const { start, end } = getPeriod("week", 0, NOW);
    expect(start).toEqual(new Date(2026, 10, 16));
    expect(end).toEqual(new Date(2026, 10, 23));
  });

  it("treats Sunday as the end of the week", () => {
    const sunday = new Date(2026, 10, 22, 9);
    expect(getPeriod("week", 0, sunday).start).toEqual(new Date(2026, 10, 16));
  });

  it("moves by whole weeks", () => {
    expect(getPeriod("week", -1, NOW).start).toEqual(new Date(2026, 10, 9));
    expect(getPeriod("week", 2, NOW).start).toEqual(new Date(2026, 10, 30));
  });

  it("covers calendar months, across a year end", () => {
    expect(getPeriod("month", 0, NOW)).toEqual({
      start: new Date(2026, 10, 1),
      end: new Date(2026, 11, 1),
    });
    expect(getPeriod("month", 2, NOW).start).toEqual(new Date(2027, 0, 1));
  });

  it("measures the length in days", () => {
    expect(getPeriodDays(getPeriod("week", 0, NOW))).toBe(7);
    expect(getPeriodDays(getPeriod("month", 0, NOW))).toBe(30);
  });
});

describe("getRelativeName", () => {
  it("names nearby periods only", () => {
    expect(getRelativeName("week", 0)).toBe("This week");
    expect(getRelativeName("month", -1)).toBe("Last month");
    expect(getRelativeName("week", -3)).toBeNull();
  });
});
