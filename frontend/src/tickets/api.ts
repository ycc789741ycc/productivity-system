import { apiRequest } from "../api/client";
import type {
  Ticket,
  TicketCreateInput,
  TicketEventListResponse,
  TicketListFilters,
  TicketListResponse,
  TicketStatus,
  TicketUpdateInput,
} from "./types";

const BASE = "/api/v1/tickets";

interface ListParams extends TicketListFilters {
  cursor?: string | null;
  limit?: number;
}

export async function listTickets(
  params: ListParams = {},
  signal?: AbortSignal,
): Promise<TicketListResponse> {
  return apiRequest<TicketListResponse>(BASE, {
    query: {
      status: params.status,
      priority: params.priority,
      cursor: params.cursor,
      limit: params.limit,
      archived: params.archived,
      q: params.q || undefined,
      sort: params.sort === "due" ? "due" : undefined,
    },
    signal,
  });
}

export async function getTicket(id: string, signal?: AbortSignal): Promise<Ticket> {
  return apiRequest<Ticket>(`${BASE}/${id}`, { signal });
}

export async function listTicketEvents(
  id: string,
  signal?: AbortSignal,
): Promise<TicketEventListResponse> {
  return apiRequest<TicketEventListResponse>(`${BASE}/${id}/events`, { signal });
}

export async function createTicket(input: TicketCreateInput): Promise<Ticket> {
  return apiRequest<Ticket>(BASE, { method: "POST", body: input });
}

export async function updateTicket(id: string, input: TicketUpdateInput): Promise<Ticket> {
  return apiRequest<Ticket>(`${BASE}/${id}`, { method: "PATCH", body: input });
}

export async function transitionTicket(id: string, status: TicketStatus): Promise<Ticket> {
  return apiRequest<Ticket>(`${BASE}/${id}/status`, { method: "PUT", body: { status } });
}

export async function archiveTicket(id: string, archived: boolean): Promise<Ticket> {
  return apiRequest<Ticket>(`${BASE}/${id}/archive`, {
    method: "PUT",
    body: { archived },
  });
}

export async function deleteTicket(id: string): Promise<void> {
  await apiRequest<void>(`${BASE}/${id}`, { method: "DELETE" });
}
