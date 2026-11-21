import { useQuery, type UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import { getTicketStats } from "./api";
import type { TicketStats } from "./types";

/** Under the tickets key, so every ticket mutation refreshes the stats. */
export const TICKET_STATS_KEY = ["tickets", "stats"] as const;

export function useTicketStats(start: Date, end: Date): UseQueryResult<TicketStats, ApiError> {
  return useQuery<TicketStats, ApiError>({
    queryKey: [...TICKET_STATS_KEY, start.toISOString(), end.toISOString()],
    queryFn: ({ signal }) => getTicketStats(start, end, signal),
  });
}
