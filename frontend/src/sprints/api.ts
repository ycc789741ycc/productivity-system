import { apiRequest } from "../api/client";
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

const SPRINTS = "/api/v1/sprints";
const BACKLOG = "/api/v1/backlog";
const PROPOSALS = "/api/v1/sprint-proposals";

function sprintPath(id: string): string {
  return `${SPRINTS}/${encodeURIComponent(id)}`;
}

export async function getSprintOverview(signal?: AbortSignal): Promise<SprintOverview> {
  return apiRequest<SprintOverview>(`${SPRINTS}/overview`, { signal });
}

export async function getBacklog(signal?: AbortSignal): Promise<BacklogResponse> {
  return apiRequest<BacklogResponse>(BACKLOG, { signal });
}

export async function getSprintTickets(id: string, signal?: AbortSignal): Promise<BacklogTicket[]> {
  const body = await apiRequest<{ items: BacklogTicket[] }>(`${sprintPath(id)}/tickets`, {
    signal,
  });
  return body.items;
}

export async function updateBacklogOrder(ticketIds: string[]): Promise<void> {
  return apiRequest<void>(`${BACKLOG}/order`, { method: "PUT", body: { ticket_ids: ticketIds } });
}

export async function createSprint(input: { start_at: string; goal?: string }): Promise<Sprint> {
  return apiRequest<Sprint>(SPRINTS, { method: "POST", body: input });
}

export async function updateSprint(id: string, input: SprintUpdateInput): Promise<Sprint> {
  return apiRequest<Sprint>(sprintPath(id), { method: "PATCH", body: input });
}

export async function startSprint(id: string): Promise<Sprint> {
  return apiRequest<Sprint>(`${sprintPath(id)}/start`, { method: "POST" });
}

export async function closeSprint(id: string): Promise<SprintCloseResult> {
  return apiRequest<SprintCloseResult>(`${sprintPath(id)}/close`, { method: "POST" });
}

export async function addTicketToSprint(sprintId: string, ticketId: string): Promise<void> {
  return apiRequest<void>(`${sprintPath(sprintId)}/tickets/${encodeURIComponent(ticketId)}`, {
    method: "PUT",
  });
}

export async function removeTicketFromSprint(sprintId: string, ticketId: string): Promise<void> {
  return apiRequest<void>(`${sprintPath(sprintId)}/tickets/${encodeURIComponent(ticketId)}`, {
    method: "DELETE",
  });
}

export async function getPendingProposal(
  sprintId: string,
  signal?: AbortSignal,
): Promise<Proposal | null> {
  return apiRequest<Proposal | null>(`${sprintPath(sprintId)}/proposals/pending`, { signal });
}

export async function applyProposal(
  id: string,
  input: ProposalApplyInput,
): Promise<ProposalApplyResult> {
  return apiRequest<ProposalApplyResult>(`${PROPOSALS}/${encodeURIComponent(id)}/apply`, {
    method: "POST",
    body: input,
  });
}

export async function dismissProposal(id: string): Promise<Proposal> {
  return apiRequest<Proposal>(`${PROPOSALS}/${encodeURIComponent(id)}/dismiss`, {
    method: "POST",
  });
}
