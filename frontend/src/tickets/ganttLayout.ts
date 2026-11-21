import type { Ticket } from "./types";

export const DAY_MS = 86_400_000;
/** Bar length for a ticket with no due date. */
const DEFAULT_SPAN_DAYS = 7;

export function startOfUtcDay(ms: number): number {
  return Math.floor(ms / DAY_MS) * DAY_MS;
}

export interface Span {
  start: number;
  end: number;
}

export function spanOf(t: Ticket): Span {
  const s = new Date(t.start_at).getTime();
  const e = t.due_at ? new Date(t.due_at).getTime() : s + DEFAULT_SPAN_DAYS * DAY_MS;
  return { start: s, end: Math.max(e, s + DAY_MS) };
}

export interface TimelineRange {
  /** UTC midnight of the first day shown. */
  start: number;
  /** UTC midnight after the last day shown. */
  end: number;
  days: number;
}

/** The whole days spanned by the tickets' bars, or null when there are none. */
export function getTimelineRange(tickets: readonly Ticket[]): TimelineRange | null {
  if (tickets.length === 0) return null;
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  for (const t of tickets) {
    const s = spanOf(t);
    if (s.start < min) min = s.start;
    if (s.end > max) max = s.end;
  }
  const start = startOfUtcDay(min);
  const end = startOfUtcDay(max) + DAY_MS;
  return { start, end, days: Math.max(1, Math.round((end - start) / DAY_MS)) };
}
