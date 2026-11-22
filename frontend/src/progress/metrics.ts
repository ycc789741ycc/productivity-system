import { formatHours } from "../tickets";
import type { PlanBreakdown, ProgressUnit } from "./types";

/** Whole percent of `part` in `whole`, or null when `whole` is 0 or unknown. */
export function getPercent(part: number, whole: number | null): number | null {
  if (!whole) return null;
  return Math.round((part / whole) * 100);
}

export function formatPercent(percent: number | null): string {
  return percent === null ? "—" : `${percent}%`;
}

/** "12" tickets or "12 h" of estimates. */
export function formatAmount(value: number, unit: ProgressUnit): string {
  return unit === "hours" ? formatHours(value) : String(value);
}

/** "+3", "−1.5 h", "±0" against the previous period. */
export function formatDelta(current: number, previous: number, unit: ProgressUnit): string {
  const diff = Math.round((current - previous) * 10) / 10;
  if (diff === 0) return "±0";
  const sign = diff > 0 ? "+" : "−";
  return `${sign}${formatAmount(Math.abs(diff), unit)}`;
}

/** Cycle time: hours under two days, days after: "5 h", "1.8 d". */
export function formatCycle(hours: number | null): string {
  if (hours === null) return "—";
  if (hours < 1) return "< 1 h";
  if (hours < 48) return `${Math.round(hours)} h`;
  return `${(hours / 24).toFixed(1)} d`;
}

export interface PlanValues {
  planned: number;
  done: number;
  failed: number;
  carried: number;
  unplanned: number;
}

/** The plan breakdown in the chosen unit. */
export function getPlanValues(plan: PlanBreakdown, unit: ProgressUnit): PlanValues {
  return unit === "hours"
    ? {
        planned: plan.planned_hours,
        done: plan.done_hours,
        failed: plan.failed_hours,
        carried: plan.carried_hours,
        unplanned: plan.unplanned_done_hours,
      }
    : {
        planned: plan.planned_count,
        done: plan.done_count,
        failed: plan.failed_count,
        carried: plan.carried_count,
        unplanned: plan.unplanned_done_count,
      };
}

/** Width of `value` on a bar whose full length is `scale`, as a CSS percent. */
export function getBarWidth(value: number, scale: number): string {
  if (scale <= 0) return "0%";
  return `${Math.min(100, (value / scale) * 100)}%`;
}

/** Days late: "+0.5 d", "+3 d", "—" when there is nothing to show. */
export function formatSlipDays(days: number | null): string {
  if (days === null) return "—";
  const rounded = Math.round(days * 10) / 10;
  return `+${Number.isInteger(rounded) ? rounded : rounded.toFixed(1)} d`;
}

/** The median slip against the period before, for the figure's subline. */
export function describeSlipChange(current: number | null, previous: number | null): string {
  if (previous === null) return "nothing late the period before";
  if (current === null) return `vs ${formatSlipDays(previous)} the period before`;
  const diff = Math.round((current - previous) * 10) / 10;
  const trend = diff > 0 ? "later" : diff < 0 ? "sooner" : "same";
  return `vs ${formatSlipDays(previous)} the period before (${trend})`;
}
