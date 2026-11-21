import { describe, expect, it } from "vitest";

import { formatEstimate, formatEstimateSize, formatHours, getEstimatedHours } from "./estimate";

describe("estimate formatting", () => {
  it("labels each size", () => {
    expect(formatEstimate(30)).toBe("½ h");
    expect(formatEstimate(240)).toBe("4 h");
    expect(formatEstimateSize(960)).toBe("16");
  });

  it("rounds totals to one decimal", () => {
    expect(formatHours(12)).toBe("12 h");
    expect(formatHours(4.5)).toBe("4.5 h");
    expect(formatHours(2.04)).toBe("2 h");
    expect(formatHours(0)).toBe("0 h");
  });

  it("adds up only estimated tickets", () => {
    expect(
      getEstimatedHours([
        { estimate_minutes: 30 },
        { estimate_minutes: null },
        { estimate_minutes: 240 },
      ]),
    ).toBe(4.5);
  });
});
