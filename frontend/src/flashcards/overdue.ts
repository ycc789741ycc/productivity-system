const MINUTE_MS = 60_000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;

/**
 * Human-readable "how overdue" label for a due card, e.g. "Due now",
 * "Overdue by 25m", "Overdue by 3h", "Overdue by 2d".
 *
 * Returns null when there is no schedule (archived) or the card is not
 * yet due — the review queue only holds due cards, but a refetch can lag
 * behind the clock, so callers must handle the not-due case.
 */
export function getOverdueLabel(nextReviewAt: string | null, now: Date): string | null {
  if (nextReviewAt === null) return null;
  const dueMs = Date.parse(nextReviewAt);
  if (Number.isNaN(dueMs)) return null;
  const overdueMs = now.getTime() - dueMs;
  if (overdueMs < 0) return null;
  if (overdueMs < MINUTE_MS) return "Due now";
  if (overdueMs < HOUR_MS) return `Overdue by ${Math.floor(overdueMs / MINUTE_MS)}m`;
  if (overdueMs < DAY_MS) return `Overdue by ${Math.floor(overdueMs / HOUR_MS)}h`;
  return `Overdue by ${Math.floor(overdueMs / DAY_MS)}d`;
}
