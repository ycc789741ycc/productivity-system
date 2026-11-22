import type { AttemptSummary } from "./types";

export function formatScore(points: number, maxPoints: number): string {
  if (maxPoints <= 0) return "—";
  return `${points}/${maxPoints} · ${Math.round((points / maxPoints) * 100)}%`;
}

export function formatDay(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

/** One line describing an attempt, as the skill panel and results show it. */
export function getAttemptLine(attempt: AttemptSummary): string {
  const by = attempt.grader === "ChatGPT" ? "ChatGPT" : "you";
  if (attempt.status === "Awaiting evaluation") {
    return `Submitted · open answer waiting for ${by}`;
  }
  return `${attempt.status} · ${formatScore(attempt.points, attempt.max_points)}`;
}
