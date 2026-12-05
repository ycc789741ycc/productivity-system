import { apiRequest } from "../api/client";
import type {
  Material,
  MaterialFilters,
  MaterialInput,
  MaterialListResponse,
  MaterialUpdate,
  TicketMaterialListResponse,
} from "./types";

const MATERIALS = "/api/v1/materials";
const TICKETS = "/api/v1/tickets";
const SKILLS = "/api/v1/learning-skills";

export async function listMaterials(
  filters: MaterialFilters,
  signal?: AbortSignal,
): Promise<MaterialListResponse> {
  return apiRequest<MaterialListResponse>(MATERIALS, { query: { ...filters }, signal });
}

export async function getMaterial(id: string, signal?: AbortSignal): Promise<Material> {
  return apiRequest<Material>(`${MATERIALS}/${id}`, { signal });
}

export async function createMaterial(input: MaterialInput): Promise<Material> {
  return apiRequest<Material>(MATERIALS, { method: "POST", body: input });
}

export async function updateMaterial(id: string, update: MaterialUpdate): Promise<Material> {
  return apiRequest<Material>(`${MATERIALS}/${id}`, { method: "PATCH", body: update });
}

export async function deleteMaterial(id: string): Promise<void> {
  return apiRequest<void>(`${MATERIALS}/${id}`, { method: "DELETE" });
}

/** Deletes up to 100 of your materials at once; returns how many went. */
export async function deleteMaterials(ids: string[]): Promise<{ deleted: number }> {
  return apiRequest<{ deleted: number }>(`${MATERIALS}/bulk-delete`, {
    method: "POST",
    body: { ids },
  });
}

export async function setMaterialRead(id: string, isRead: boolean): Promise<Material> {
  return apiRequest<Material>(`${MATERIALS}/${id}/read`, { method: isRead ? "PUT" : "DELETE" });
}

export async function listTicketMaterials(
  ticketId: string,
  signal?: AbortSignal,
): Promise<TicketMaterialListResponse> {
  return apiRequest<TicketMaterialListResponse>(`${TICKETS}/${ticketId}/materials`, { signal });
}

export async function setTicketLink(
  ticketId: string,
  materialId: string,
  isLinked: boolean,
): Promise<void> {
  return apiRequest<void>(`${TICKETS}/${ticketId}/materials/${materialId}`, {
    method: isLinked ? "PUT" : "DELETE",
  });
}

export async function setSkillLink(
  skillId: string,
  materialId: string,
  isLinked: boolean,
): Promise<void> {
  return apiRequest<void>(`${SKILLS}/${skillId}/materials/${materialId}`, {
    method: isLinked ? "PUT" : "DELETE",
  });
}
