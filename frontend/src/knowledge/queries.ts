import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import {
  createMaterial,
  deleteMaterial,
  deleteMaterials,
  getMaterial,
  listMaterials,
  listTicketMaterials,
  setMaterialRead,
  setSkillLink,
  setTicketLink,
  updateMaterial,
} from "./api";
import type {
  Material,
  MaterialFilters,
  MaterialInput,
  MaterialListResponse,
  MaterialUpdate,
  TicketMaterialListResponse,
} from "./types";

const KNOWLEDGE_KEY = ["knowledge"] as const;

// Read state and links show on tickets and skills too, so every change
// refreshes all knowledge queries; they are few and cheap.
function useInvalidateKnowledge() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: KNOWLEDGE_KEY });
}

export function useMaterials(
  filters: MaterialFilters,
  options?: { enabled?: boolean },
): UseQueryResult<MaterialListResponse, ApiError> {
  return useQuery<MaterialListResponse, ApiError>({
    queryKey: [...KNOWLEDGE_KEY, "list", filters],
    queryFn: ({ signal }) => listMaterials(filters, signal),
    placeholderData: keepPreviousData,
    // ChatGPT saves materials from another app, so pick them up on focus.
    refetchOnWindowFocus: true,
    enabled: options?.enabled ?? true,
  });
}

export function useMaterial(id: string | undefined): UseQueryResult<Material, ApiError> {
  return useQuery<Material, ApiError>({
    queryKey: [...KNOWLEDGE_KEY, "material", id],
    queryFn: ({ signal }) => getMaterial(id as string, signal),
    enabled: Boolean(id),
  });
}

export function useTicketMaterials(
  ticketId: string | undefined,
): UseQueryResult<TicketMaterialListResponse, ApiError> {
  return useQuery<TicketMaterialListResponse, ApiError>({
    queryKey: [...KNOWLEDGE_KEY, "ticket", ticketId],
    queryFn: ({ signal }) => listTicketMaterials(ticketId as string, signal),
    enabled: Boolean(ticketId),
  });
}

export function useCreateMaterial() {
  const invalidate = useInvalidateKnowledge();
  return useMutation<Material, ApiError, MaterialInput>({
    mutationFn: createMaterial,
    onSuccess: invalidate,
  });
}

export function useUpdateMaterial(id: string) {
  const invalidate = useInvalidateKnowledge();
  return useMutation<Material, ApiError, MaterialUpdate>({
    mutationFn: (update) => updateMaterial(id, update),
    onSuccess: invalidate,
  });
}

export function useDeleteMaterial() {
  const invalidate = useInvalidateKnowledge();
  return useMutation<void, ApiError, string>({ mutationFn: deleteMaterial, onSuccess: invalidate });
}

export function useDeleteMaterials() {
  const invalidate = useInvalidateKnowledge();
  return useMutation<{ deleted: number }, ApiError, string[]>({
    mutationFn: deleteMaterials,
    onSuccess: invalidate,
  });
}

export function useSetMaterialRead() {
  const invalidate = useInvalidateKnowledge();
  return useMutation<Material, ApiError, { id: string; isRead: boolean }>({
    mutationFn: ({ id, isRead }) => setMaterialRead(id, isRead),
    onSuccess: invalidate,
  });
}

export function useSetTicketLink(ticketId: string) {
  const invalidate = useInvalidateKnowledge();
  return useMutation<void, ApiError, { materialId: string; isLinked: boolean }>({
    mutationFn: ({ materialId, isLinked }) => setTicketLink(ticketId, materialId, isLinked),
    onSuccess: invalidate,
  });
}

export function useSetSkillLink(skillId: string) {
  const invalidate = useInvalidateKnowledge();
  return useMutation<void, ApiError, { materialId: string; isLinked: boolean }>({
    mutationFn: ({ materialId, isLinked }) => setSkillLink(skillId, materialId, isLinked),
    onSuccess: invalidate,
  });
}
