import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import {
  addTicketToSprint,
  applyProposal,
  closeSprint,
  createSprint,
  dismissProposal,
  getBacklog,
  getPendingProposal,
  getSprintOverview,
  getSprintTickets,
  removeTicketFromSprint,
  startSprint,
  updateBacklogOrder,
  updateSprint,
} from "./api";
import type {
  BacklogResponse,
  BacklogTicket,
  Proposal,
  ProposalApplyInput,
  ProposalApplyResult,
  Sprint,
  SprintCloseResult,
  SprintOverview,
  SprintUpdateInput,
} from "./types";

/** Under the tickets key, so any ticket change refreshes sprints too and
 * any sprint change refreshes ticket lists and stats. */
const TICKETS_KEY = ["tickets"] as const;
const SPRINTS_KEY = [...TICKETS_KEY, "sprints"] as const;

export function useSprintOverview(): UseQueryResult<SprintOverview, ApiError> {
  return useQuery<SprintOverview, ApiError>({
    queryKey: [...SPRINTS_KEY, "overview"],
    queryFn: ({ signal }) => getSprintOverview(signal),
  });
}

export function useBacklog(): UseQueryResult<BacklogResponse, ApiError> {
  return useQuery<BacklogResponse, ApiError>({
    queryKey: [...SPRINTS_KEY, "backlog"],
    queryFn: ({ signal }) => getBacklog(signal),
  });
}

export function useSprintTickets(
  id: string | undefined,
): UseQueryResult<BacklogTicket[], ApiError> {
  return useQuery<BacklogTicket[], ApiError>({
    queryKey: [...SPRINTS_KEY, "tickets", id ?? ""],
    queryFn: ({ signal }) => getSprintTickets(id as string, signal),
    enabled: Boolean(id),
  });
}

export function usePendingProposal(
  sprintId: string | undefined,
): UseQueryResult<Proposal | null, ApiError> {
  return useQuery<Proposal | null, ApiError>({
    queryKey: [...SPRINTS_KEY, "proposal", sprintId ?? ""],
    queryFn: ({ signal }) => getPendingProposal(sprintId as string, signal),
    enabled: Boolean(sprintId),
  });
}

function useInvalidating<TData, TVars>(mutationFn: (vars: TVars) => Promise<TData>) {
  const qc = useQueryClient();
  return useMutation<TData, ApiError, TVars>({
    mutationFn,
    onSettled: () => qc.invalidateQueries({ queryKey: TICKETS_KEY }),
  });
}

export function useCreateSprint() {
  return useInvalidating<Sprint, { start_at: string; goal?: string }>(createSprint);
}

export function useUpdateSprint(id: string) {
  return useInvalidating<Sprint, SprintUpdateInput>((input) => updateSprint(id, input));
}

export function useStartSprint() {
  return useInvalidating<Sprint, string>(startSprint);
}

export function useCloseSprint() {
  return useInvalidating<SprintCloseResult, string>(closeSprint);
}

export function useSprintMembership() {
  return useInvalidating<void, { sprintId: string; ticketId: string; isInSprint: boolean }>(
    ({ sprintId, ticketId, isInSprint }) =>
      isInSprint
        ? addTicketToSprint(sprintId, ticketId)
        : removeTicketFromSprint(sprintId, ticketId),
  );
}

export function useReorderBacklog() {
  return useInvalidating<void, string[]>(updateBacklogOrder);
}

export function useApplyProposal() {
  return useInvalidating<ProposalApplyResult, { id: string; input: ProposalApplyInput }>(
    ({ id, input }) => applyProposal(id, input),
  );
}

export function useDismissProposal() {
  return useInvalidating<Proposal, string>(dismissProposal);
}
