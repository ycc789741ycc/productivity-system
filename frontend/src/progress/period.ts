import type { PeriodKind } from "./types";

export interface PeriodRange {
  /** Inclusive, local midnight. */
  start: Date;
  /** Exclusive, local midnight. */
  end: Date;
}

/**
 * The week (Monday to Sunday) or calendar month holding `now`, moved by
 * `offset` periods (-1 = the one before). Boundaries are local midnights.
 */
export function getPeriod(kind: PeriodKind, offset: number, now: Date): PeriodRange {
  if (kind === "month") {
    const start = new Date(now.getFullYear(), now.getMonth() + offset, 1);
    const end = new Date(now.getFullYear(), now.getMonth() + offset + 1, 1);
    return { start, end };
  }
  const daysSinceMonday = (now.getDay() + 6) % 7;
  const start = new Date(
    now.getFullYear(),
    now.getMonth(),
    now.getDate() - daysSinceMonday + offset * 7,
  );
  const end = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 7);
  return { start, end };
}

/** Length of the period in days, for scaling a weekly figure. */
export function getPeriodDays(range: PeriodRange): number {
  return Math.round((range.end.getTime() - range.start.getTime()) / 86_400_000);
}

function formatDay(date: Date, withYear: boolean): string {
  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    ...(withYear ? { year: "numeric" } : {}),
  });
}

/** "This week", "Last week", "Next month", or null further away. */
export function getRelativeName(kind: PeriodKind, offset: number): string | null {
  const unit = kind === "week" ? "week" : "month";
  if (offset === 0) return `This ${unit}`;
  if (offset === -1) return `Last ${unit}`;
  if (offset === 1) return `Next ${unit}`;
  return null;
}

/** "Nov 16 – Nov 22, 2026" for a week, "November 2026" for a month. */
export function formatPeriodRange(kind: PeriodKind, range: PeriodRange): string {
  if (kind === "month") {
    return range.start.toLocaleDateString(undefined, { month: "long", year: "numeric" });
  }
  const last = new Date(range.end.getFullYear(), range.end.getMonth(), range.end.getDate() - 1);
  return `${formatDay(range.start, false)} – ${formatDay(last, true)}`;
}
