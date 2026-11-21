/** The fixed sizes a time estimate can take, in minutes (ADR 0006). */
export const ESTIMATE_MINUTES = [30, 60, 120, 240, 480, 960] as const;
export type EstimateMinutes = (typeof ESTIMATE_MINUTES)[number];

/** Whole hours, or ½ for half an hour: "½", "4". */
function formatHourNumber(hours: number): string {
  if (hours === 0.5) return "½";
  return Number.isInteger(hours) ? String(hours) : hours.toFixed(1).replace(/\.0$/, "");
}

/** Label for one estimate: "½ h", "4 h". */
export function formatEstimate(minutes: number): string {
  return `${formatHourNumber(minutes / 60)} h`;
}

/** Label for an estimate size on its own, as on the picker: "½", "16". */
export function formatEstimateSize(minutes: number): string {
  return formatHourNumber(minutes / 60);
}

/** A total of estimated hours: "12 h", "4.5 h", "0 h". */
export function formatHours(hours: number): string {
  const rounded = Math.round(hours * 10) / 10;
  return `${Number.isInteger(rounded) ? rounded : rounded.toFixed(1)} h`;
}

/** Sum of estimates in hours; unestimated tickets add nothing. */
export function getEstimatedHours(tickets: readonly { estimate_minutes: number | null }[]): number {
  return tickets.reduce((sum, t) => sum + (t.estimate_minutes ?? 0), 0) / 60;
}
