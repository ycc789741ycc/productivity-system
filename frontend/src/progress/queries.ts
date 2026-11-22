import { useQuery, type UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import { getTicketStats } from "./api";
import type { TicketStats } from "./types";

/** Under the tickets key, so every ticket mutation refreshes the stats. */
export const TICKET_STATS_KEY = ["tickets", "stats"] as const;

interface StatsOptions {
  /** Count the plan as this sprint's tickets instead of by date. */
  sprintId?: string | null;
  enabled?: boolean;
}

export function useTicketStats(
  start: Date,
  end: Date,
  { sprintId = null, enabled = true }: StatsOptions = {},
): UseQueryResult<TicketStats, ApiError> {
  return useQuery<TicketStats, ApiError>({
    queryKey: [...TICKET_STATS_KEY, start.toISOString(), end.toISOString(), sprintId],
    queryFn: ({ signal }) => getTicketStats(start, end, signal, sprintId),
    enabled,
  });
}
