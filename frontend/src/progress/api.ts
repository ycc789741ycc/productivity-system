import { apiRequest } from "../api/client";
import type { TicketStats } from "./types";

/** Progress over [start, end). Sent as UTC instants of local boundaries. */
export async function getTicketStats(
  start: Date,
  end: Date,
  signal?: AbortSignal,
): Promise<TicketStats> {
  return apiRequest<TicketStats>("/api/v1/tickets/stats", {
    query: { start: start.toISOString(), end: end.toISOString() },
    signal,
  });
}
