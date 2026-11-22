import type { BacklogTicket, Forecast, Sprint } from "./types";

/** Local midnight of the day holding `date`. */
function getMidnight(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

/**
 * Where the next sprint starts: when the latest sprint ends, or today's
 * local midnight if that is already past (or there is no sprint yet).
 */
export function getNextSprintStart(latest: Sprint | null, now: Date): Date {
  const today = getMidnight(now);
  if (!latest) return today;
  const end = new Date(latest.end_at);
  return end > today ? end : today;
}

export interface CommitLoad {
  carriedHours: number;
  pulledHours: number;
  committedHours: number;
  forecastHours: number | null;
  /** "under" leaves slack, "tight" is within the likely range, "over" past it. */
  state: "under" | "tight" | "over" | "unknown";
}

export function getCommitLoad(tickets: readonly BacklogTicket[], forecast: Forecast): CommitLoad {
  let carried = 0;
  let pulled = 0;
  for (const t of tickets) {
    const hours = (t.estimate_minutes ?? 0) / 60;
    if (t.is_carried_over) carried += hours;
    else pulled += hours;
  }
  const committed = carried + pulled;
  const target = forecast.forecast_hours;
  let state: CommitLoad["state"] = "unknown";
  if (target !== null) {
    const ceiling = Math.max(target, (forecast.high_hours ?? target) + forecast.adjustment_hours);
    state = committed <= target ? "under" : committed <= ceiling ? "tight" : "over";
  }
  return {
    carriedHours: carried,
    pulledHours: pulled,
    committedHours: committed,
    forecastHours: target,
    state,
  };
}

export interface BurndownPoint {
  day: Date;
  remainingHours: number;
}

/**
 * Estimated hours left at the end of each day of the sprint, up to `now`:
 * the sprint's scope minus what was resolved by then. Failed work leaves
 * the scope the same way Done work does.
 */
export function getBurndown(
  tickets: readonly BacklogTicket[],
  sprint: Sprint,
  now: Date,
): BurndownPoint[] {
  const start = new Date(sprint.start_at);
  const end = new Date(sprint.end_at);
  const scope = tickets.reduce((sum, t) => sum + (t.estimate_minutes ?? 0), 0) / 60;
  const points: BurndownPoint[] = [{ day: start, remainingHours: scope }];
  for (
    let day = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 1);
    day <= end && day <= new Date(now.getTime() + 86_400_000);
    day = new Date(day.getFullYear(), day.getMonth(), day.getDate() + 1)
  ) {
    const cutoff = day < now ? day : now;
    const resolved = tickets
      .filter((t) => t.resolved_at !== null && new Date(t.resolved_at) < cutoff)
      .reduce((sum, t) => sum + (t.estimate_minutes ?? 0), 0);
    points.push({ day: cutoff, remainingHours: scope - resolved / 60 });
    if (cutoff === now) break;
  }
  return points;
}

/** Whole days between `now` and the sprint's end, never negative. */
export function getDaysLeft(sprint: Sprint, now: Date): number {
  return Math.max(0, Math.ceil((new Date(sprint.end_at).getTime() - now.getTime()) / 86_400_000));
}

/** "Nov 23 – Nov 29" for a sprint (end is exclusive). */
export function formatSprintRange(sprint: Pick<Sprint, "start_at" | "end_at">): string {
  const start = new Date(sprint.start_at);
  const last = new Date(new Date(sprint.end_at).getTime() - 1);
  const fmt = (d: Date) => d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  return `${fmt(start)} – ${fmt(last)}`;
}
