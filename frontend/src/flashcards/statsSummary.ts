import type { TagStats } from "./types";

export const UNTAGGED = "__untagged__";

export function getTagDisplayName(tag: string): string {
  return tag === UNTAGGED ? "Untagged" : tag;
}

/** Whole-percent got-it rate, 0 when there were no reviews. */
export function getGotItRate(stats: Pick<TagStats, "total_reviews" | "got_it_count">): number {
  return stats.total_reviews > 0 ? Math.round((stats.got_it_count / stats.total_reviews) * 100) : 0;
}

export interface TagHighlights {
  topicCount: number;
  longestStreak: { tag: string; streak: number } | null;
  busiest: { tag: string; reviews: number } | null;
  weakest: { tag: string; rate: number } | null;
}

/**
 * Per-topic highlights for the KPI row. The API reports each tag
 * separately and a card with several tags counts toward each of them, so
 * these are deliberately per-tag maxima/minima rather than cross-tag sums,
 * which would double-count multi-tag cards.
 */
export function getTagHighlights(tags: readonly TagStats[]): TagHighlights {
  const reviewed = tags.filter((t) => t.total_reviews > 0);
  let longestStreak: TagHighlights["longestStreak"] = null;
  let busiest: TagHighlights["busiest"] = null;
  let weakest: TagHighlights["weakest"] = null;
  for (const t of reviewed) {
    const name = getTagDisplayName(t.tag);
    if (t.streak > 0 && (longestStreak === null || t.streak > longestStreak.streak)) {
      longestStreak = { tag: name, streak: t.streak };
    }
    if (busiest === null || t.total_reviews > busiest.reviews) {
      busiest = { tag: name, reviews: t.total_reviews };
    }
    const rate = getGotItRate(t);
    if (weakest === null || rate < weakest.rate) {
      weakest = { tag: name, rate };
    }
  }
  return { topicCount: reviewed.length, longestStreak, busiest, weakest };
}
