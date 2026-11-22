import { describe, expect, it } from "vitest";

import {
  describeSlipChange,
  formatCycle,
  formatSlipDays,
  formatDelta,
  formatPercent,
  getBarWidth,
  getPercent,
  getPlanValues,
} from "./metrics";
import type { PlanBreakdown } from "./types";

describe("metrics", () => {
  it("returns no percent without a whole", () => {
    expect(getPercent(45, 40)).toBe(113);
    expect(getPercent(3, 0)).toBeNull();
    expect(getPercent(3, null)).toBeNull();
    expect(formatPercent(null)).toBe("—");
  });

  it("formats deltas in either unit", () => {
    expect(formatDelta(12, 9, "tickets")).toBe("+3");
    expect(formatDelta(30, 34.5, "hours")).toBe("−4.5 h");
    expect(formatDelta(5, 5, "tickets")).toBe("±0");
  });

  it("formats cycle time in hours, then days", () => {
    expect(formatCycle(null)).toBe("—");
    expect(formatCycle(0.4)).toBe("< 1 h");
    expect(formatCycle(5.4)).toBe("5 h");
    expect(formatCycle(43)).toBe("43 h");
    expect(formatCycle(60)).toBe("2.5 d");
  });

  it("picks the plan in the chosen unit", () => {
    const plan: PlanBreakdown = {
      planned_count: 15,
      planned_hours: 45,
      estimated_count: 13,
      done_count: 12,
      done_hours: 32,
      failed_count: 2,
      failed_hours: 5,
      carried_count: 1,
      carried_hours: 8,
      unplanned_done_count: 2,
      unplanned_done_hours: 4,
    };
    expect(getPlanValues(plan, "tickets").done).toBe(12);
    expect(getPlanValues(plan, "hours")).toEqual({
      planned: 45,
      done: 32,
      failed: 5,
      carried: 8,
      unplanned: 4,
    });
  });

  it("caps bar widths at the scale", () => {
    expect(getBarWidth(20, 40)).toBe("50%");
    expect(getBarWidth(50, 40)).toBe("100%");
    expect(getBarWidth(5, 0)).toBe("0%");
  });
});

describe("formatSlipDays", () => {
  it("shows days late with one decimal at most", () => {
    expect(formatSlipDays(null)).toBe("—");
    expect(formatSlipDays(0)).toBe("+0 d");
    expect(formatSlipDays(1.5)).toBe("+1.5 d");
    expect(formatSlipDays(2.25)).toBe("+2.3 d");
    expect(formatSlipDays(3)).toBe("+3 d");
  });
});

describe("describeSlipChange", () => {
  it("compares the median with the period before", () => {
    expect(describeSlipChange(2, 1)).toBe("vs +1 d the period before (later)");
    expect(describeSlipChange(1, 2)).toBe("vs +2 d the period before (sooner)");
    expect(describeSlipChange(1, 1)).toBe("vs +1 d the period before (same)");
    expect(describeSlipChange(null, 1)).toBe("vs +1 d the period before");
    expect(describeSlipChange(1, null)).toBe("nothing late the period before");
  });
});
