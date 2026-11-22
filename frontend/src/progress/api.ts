import { apiRequest } from "../api/client";
import type { TicketStats } from "./types";

/** Progress over [start, end). Sent as UTC instants of local boundaries.
 * With `sprintId` the plan is that sprint's tickets (ADR 0008). */
export async function getTicketStats(
  start: Date,
  end: Date,
  signal?: AbortSignal,
  sprintId?: string | null,
): Promise<TicketStats> {
  return apiRequest<TicketStats>("/api/v1/tickets/stats", {
    query: { start: start.toISOString(), end: end.toISOString(), sprint_id: sprintId ?? undefined },
    signal,
  });
}
