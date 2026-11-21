import type { DailyStats, TagStats } from "./types";

export const UNTAGGED = "__untagged__";
const DAY_MS = 86_400_000;

export function getTagDisplayName(tag: string): string {
  return tag === UNTAGGED ? "Untagged" : tag;
}

/** Whole-percent got-it rate, 0 when there were no reviews. */
export function getGotItRate(stats: Pick<TagStats, "total_reviews" | "got_it_count">): number {
  return stats.total_reviews > 0 ? Math.round((stats.got_it_count / stats.total_reviews) * 100) : 0;
}

/**
 * One entry per UTC day in the window, oldest first, zero-filled. UTC so
 * "today" matches the backend's DATE_TRUNC('day', ... AT TIME ZONE 'UTC').
 */
export function getDailySeries(
  days: readonly DailyStats[],
  windowDays: number,
  now: Date,
): DailyStats[] {
  const byDate = new Map(days.map((d) => [d.date, d]));
  return Array.from({ length: windowDays }, (_, i) => {
    const date = new Date(now.getTime() - (windowDays - 1 - i) * DAY_MS).toISOString().slice(0, 10);
    return byDate.get(date) ?? { date, total_reviews: 0, got_it_count: 0, forgot_count: 0 };
  });
}
