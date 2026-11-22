import { describe, expect, it } from "vitest";

import { makeForecast, makeSprint, makeTicket } from "../test/sprints";
import { formatSprintRange, getBurndown, getCommitLoad, getNextSprintStart } from "./planning";

describe("getNextSprintStart", () => {
  const now = new Date(2026, 10, 22, 15);

  it("starts today with no sprint, or when the last one ended long ago", () => {
    expect(getNextSprintStart(null, now)).toEqual(new Date(2026, 10, 22));
    const old = makeSprint({ end_at: new Date(2026, 9, 1).toISOString() });
    expect(getNextSprintStart(old, now)).toEqual(new Date(2026, 10, 22));
  });

  it("starts when the latest sprint ends", () => {
    const current = makeSprint({ end_at: new Date(2026, 10, 23).toISOString() });
    expect(getNextSprintStart(current, now)).toEqual(new Date(2026, 10, 23));
  });
});

describe("getCommitLoad", () => {
  const tickets = [
    makeTicket({ id: "a", estimate_minutes: 240, is_carried_over: true }),
    makeTicket({ id: "b", estimate_minutes: 120, is_carried_over: true }),
    makeTicket({ id: "c", estimate_minutes: 480 }),
    makeTicket({ id: "d", estimate_minutes: null }),
  ];

  it("splits carried from pulled hours", () => {
    const load = getCommitLoad(tickets, makeForecast({ forecast_hours: 15 }));
    expect(load).toMatchObject({ carriedHours: 6, pulledHours: 8, committedHours: 14 });
    expect(load.state).toBe("under");
  });

  it("is tight inside the likely range and over past it", () => {
    expect(getCommitLoad(tickets, makeForecast({ forecast_hours: 13, high_hours: 16 })).state).toBe(
      "tight",
    );
    expect(getCommitLoad(tickets, makeForecast({ forecast_hours: 10, high_hours: 12 })).state).toBe(
      "over",
    );
  });

  it("has no state without a forecast", () => {
    const load = getCommitLoad(tickets, makeForecast({ forecast_hours: null, basis: "none" }));
    expect(load.state).toBe("unknown");
  });
});

describe("getBurndown", () => {
  it("drops by each resolved estimate, up to now", () => {
    const sprint = makeSprint({
      start_at: new Date(2026, 10, 16).toISOString(),
      end_at: new Date(2026, 10, 23).toISOString(),
    });
    const tickets = [
      makeTicket({
        id: "a",
        estimate_minutes: 240,
        resolved_at: new Date(2026, 10, 17, 10).toISOString(),
      }),
      makeTicket({ id: "b", estimate_minutes: 120 }),
    ];
    const points = getBurndown(tickets, sprint, new Date(2026, 10, 18, 12));

    expect(points.map((p) => p.remainingHours)).toEqual([6, 6, 2, 2]);
    expect(points.at(-1)?.day).toEqual(new Date(2026, 10, 18, 12));
  });
});

describe("formatSprintRange", () => {
  it("shows the last day, not the exclusive end", () => {
    const sprint = makeSprint({
      start_at: new Date(2026, 10, 23).toISOString(),
      end_at: new Date(2026, 10, 30).toISOString(),
    });
    expect(formatSprintRange(sprint)).toMatch(/23.*29/);
  });
});
