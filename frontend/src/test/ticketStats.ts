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
    slip: {
      finished_count: 0,
      finished_hours: 0,
      late_count: 0,
      late_hours: 0,
      median_slip_days: null,
      average_slip_days: null,
      max_slip_days: null,
      previous_median_slip_days: null,
      buckets: (
        ["on_time", "under_1_day", "1_to_3_days", "3_to_7_days", "over_7_days"] as const
      ).map((key) => ({ key, count: 0, hours: 0 })),
      tickets: [],
      open_late_count: 0,
      open_max_slip_days: null,
      weeks: Array.from({ length: 8 }, (_, i) => ({
        start: new Date(start.getTime() - (7 - i) * 7 * 86_400_000).toISOString(),
        finished_count: 0,
        late_count: 0,
        median_slip_days: null,
        is_complete: true,
      })),
    },
    ...overrides,
  };
}
