import type { PeriodSummary, TicketStats } from "../progress/types";

const EMPTY_SUMMARY: PeriodSummary = {
  done_count: 0,
  failed_count: 0,
  done_hours: 0,
  failed_hours: 0,
  completion_rate: null,
  due_count: 0,
  on_time_count: 0,
  median_cycle_hours: null,
};

/** An empty week of stats; pass overrides for the parts a test needs. */
export function makeTicketStats(overrides: Partial<TicketStats> = {}): TicketStats {
  const start = new Date("2026-11-09T00:00:00Z");
  return {
    period: { start: start.toISOString(), end: "2026-11-16T00:00:00.000Z" },
    weekly_capacity_hours: null,
    period_capacity_hours: null,
    current: EMPTY_SUMMARY,
    previous: EMPTY_SUMMARY,
    plan: {
      planned_count: 0,
      planned_hours: 0,
      estimated_count: 0,
      done_count: 0,
      done_hours: 0,
      failed_count: 0,
      failed_hours: 0,
      carried_count: 0,
      carried_hours: 0,
      unplanned_done_count: 0,
      unplanned_done_hours: 0,
    },
    by_priority: (["High", "Medium", "Low"] as const).map((priority) => ({
      priority,
      planned_count: 0,
      done_count: 0,
      planned_hours: 0,
      done_hours: 0,
    })),
    days: Array.from({ length: 7 }, (_, i) => ({
      start: new Date(start.getTime() + i * 86_400_000).toISOString(),
      done_count: 0,
      failed_count: 0,
      done_hours: 0,
      failed_hours: 0,
    })),
    weeks: Array.from({ length: 8 }, (_, i) => ({
      start: new Date(start.getTime() - (7 - i) * 7 * 86_400_000).toISOString(),
      done_count: 0,
      done_hours: 0,
      is_complete: true,
    })),
    velocity_hours: null,
    attention: [],
    goals: [],
    ...overrides,
  };
}
