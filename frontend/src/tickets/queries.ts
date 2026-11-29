import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import {
  archiveTicket,
  createTicket,
  createTicketComment,
  deleteTicket,
  deleteTicketComment,
  getTicket,
  listTicketComments,
  listTicketEvents,
  listTickets,
  transitionTicket,
  updateTicket,
  updateTicketComment,
} from "./api";
import type {
  Ticket,
  TicketComment,
  TicketCommentListResponse,
  TicketCreateInput,
  TicketDetail,
  TicketEventListResponse,
  TicketListFilters,
  TicketListResponse,
  TicketStatus,
  TicketUpdateInput,
} from "./types";

const TICKETS_KEY = ["tickets"] as const;

export interface ListQuery extends TicketListFilters {
  limit?: number;
  cursor?: string | null;
}

export function ticketListKey(query: ListQuery) {
  return [...TICKETS_KEY, "list", query] as const;
}

export function ticketDetailKey(id: string) {
  return [...TICKETS_KEY, "detail", id] as const;
}

export function useTicketList(
  query: ListQuery,
  { isEnabled = true }: { isEnabled?: boolean } = {},
): UseQueryResult<TicketListResponse, ApiError> {
  return useQuery<TicketListResponse, ApiError>({
    queryKey: ticketListKey(query),
    queryFn: ({ signal }) => listTickets(query, signal),
    enabled: isEnabled,
  });
}

export function useTicket(id: string | undefined): UseQueryResult<TicketDetail, ApiError> {
  return useQuery<TicketDetail, ApiError>({
    queryKey: ticketDetailKey(id ?? ""),
    queryFn: ({ signal }) => getTicket(id as string, signal),
    enabled: Boolean(id),
  });
}

export function useTicketEvents(
  id: string | undefined,
): UseQueryResult<TicketEventListResponse, ApiError> {
  // Under the tickets key, so every ticket mutation refreshes history too.
  return useQuery<TicketEventListResponse, ApiError>({
    queryKey: [...TICKETS_KEY, "events", id ?? ""],
    queryFn: ({ signal }) => listTicketEvents(id as string, signal),
    enabled: Boolean(id),
  });
}

export function useTicketComments(
  ticketId: string | undefined,
): UseQueryResult<TicketCommentListResponse, ApiError> {
  return useQuery<TicketCommentListResponse, ApiError>({
    queryKey: [...TICKETS_KEY, "comments", ticketId ?? ""],
    queryFn: ({ signal }) => listTicketComments(ticketId as string, signal),
    enabled: Boolean(ticketId),
  });
}

// Comment mutations refresh everything under the tickets key: the comment
// list, and the comment_count the detail page and board cards show.
export function useCreateTicketComment(ticketId: string) {
  const qc = useQueryClient();
  return useMutation<TicketComment, ApiError, string>({
    mutationFn: (body) => createTicketComment(ticketId, body),
    onSuccess: () => {
      void invalidateLists(qc);
    },
  });
}

export function useUpdateTicketComment(ticketId: string) {
  const qc = useQueryClient();
  return useMutation<TicketComment, ApiError, { ticketCommentId: string; body: string }>({
    mutationFn: ({ ticketCommentId, body }) => updateTicketComment(ticketId, ticketCommentId, body),
    onSuccess: () => {
      void invalidateLists(qc);
    },
  });
}

export function useDeleteTicketComment(ticketId: string) {
  const qc = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: (ticketCommentId) => deleteTicketComment(ticketId, ticketCommentId),
    onSuccess: () => {
      void invalidateLists(qc);
    },
  });
}

/** Write a mutation's ticket into the detail cache. Mutations return the
 * plain ticket, so the cached ancestors are kept until the refetch that
 * `invalidateLists` triggers replaces them. */
function setDetailFromTicket(qc: ReturnType<typeof useQueryClient>, ticket: Ticket) {
  qc.setQueryData<TicketDetail>(ticketDetailKey(ticket.id), (previous) => ({
    ancestors: previous?.ancestors ?? [],
    ...ticket,
  }));
}

function invalidateLists(qc: ReturnType<typeof useQueryClient>) {
  return qc.invalidateQueries({ queryKey: TICKETS_KEY });
}

export function useCreateTicket() {
  const qc = useQueryClient();
  return useMutation<Ticket, ApiError, TicketCreateInput>({
    mutationFn: createTicket,
    onSuccess: (ticket) => {
      setDetailFromTicket(qc, ticket);
      void invalidateLists(qc);
    },
  });
}

export function useUpdateTicket(id: string) {
  const qc = useQueryClient();
  return useMutation<Ticket, ApiError, TicketUpdateInput>({
    mutationFn: (input) => updateTicket(id, input),
    onSuccess: (ticket) => {
      setDetailFromTicket(qc, ticket);
      void invalidateLists(qc);
    },
  });
}

export function useTransitionTicket(id: string) {
  const qc = useQueryClient();
  return useMutation<Ticket, ApiError, TicketStatus>({
    mutationFn: (status) => transitionTicket(id, status),
    onSuccess: (ticket) => {
      setDetailFromTicket(qc, ticket);
      void invalidateLists(qc);
    },
  });
}

interface BoardTransitionVars {
  id: string;
  status: TicketStatus;
}

interface BoardTransitionContext {
  previous?: TicketListResponse;
}

/** Optimistic transition for the board: flips the card's status in the
 * cached list immediately, rolls back if the server rejects. */
export function useBoardTransitionTicket(query: ListQuery) {
  const qc = useQueryClient();
  return useMutation<Ticket, ApiError, BoardTransitionVars, BoardTransitionContext>({
    mutationFn: ({ id, status }) => transitionTicket(id, status),
    onMutate: async ({ id, status }) => {
      const key = ticketListKey(query);
      await qc.cancelQueries({ queryKey: key });
      const previous = qc.getQueryData<TicketListResponse>(key);
      if (previous) {
        qc.setQueryData<TicketListResponse>(key, {
          ...previous,
          items: previous.items.map((t) => (t.id === id ? { ...t, status } : t)),
        });
      }
      return { previous };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previous) {
        qc.setQueryData(ticketListKey(query), ctx.previous);
      }
    },
    onSettled: () => {
      void invalidateLists(qc);
    },
  });
}

export function useDeleteTicket() {
  const qc = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: deleteTicket,
    onSuccess: (_void, id) => {
      qc.removeQueries({ queryKey: ticketDetailKey(id) });
      void invalidateLists(qc);
    },
  });
}

interface ArchiveVars {
  id: string;
  archived: boolean;
}

export function useArchiveTicket() {
  const qc = useQueryClient();
  return useMutation<Ticket, ApiError, ArchiveVars>({
    mutationFn: ({ id, archived }) => archiveTicket(id, archived),
    onSuccess: (ticket) => {
      setDetailFromTicket(qc, ticket);
      void invalidateLists(qc);
    },
  });
}
