import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import {
  archiveFlashcard,
  createFlashcard,
  deleteFlashcard,
  generateFlashcardAnswer,
  getFlashcard,
  getFlashcardStats,
  getFlashcardTags,
  listDueFlashcards,
  listFlashcards,
  reviewFlashcard,
  updateFlashcard,
} from "./api";
import type {
  Flashcard,
  FlashcardCreateInput,
  FlashcardDueResponse,
  FlashcardListFilters,
  FlashcardListResponse,
  FlashcardStatsResponse,
  FlashcardTagsResponse,
  FlashcardUpdateInput,
  GenerateAnswerResponse,
  ReviewOutcome,
} from "./types";

const FLASHCARDS_KEY = ["flashcards"] as const;

export interface ListQuery extends FlashcardListFilters {
  limit?: number;
  cursor?: string | null;
}

export function flashcardListKey(query: ListQuery) {
  return [...FLASHCARDS_KEY, "list", query] as const;
}

export function flashcardDetailKey(id: string) {
  return [...FLASHCARDS_KEY, "detail", id] as const;
}

export function flashcardDueKey() {
  return [...FLASHCARDS_KEY, "due"] as const;
}

function invalidateAll(qc: ReturnType<typeof useQueryClient>) {
  return qc.invalidateQueries({ queryKey: FLASHCARDS_KEY });
}

export function useFlashcardList(
  query: ListQuery,
): UseQueryResult<FlashcardListResponse, ApiError> {
  return useQuery<FlashcardListResponse, ApiError>({
    queryKey: flashcardListKey(query),
    queryFn: ({ signal }) => listFlashcards(query, signal),
  });
}

export function useFlashcard(id: string | undefined): UseQueryResult<Flashcard, ApiError> {
  return useQuery<Flashcard, ApiError>({
    queryKey: flashcardDetailKey(id ?? ""),
    queryFn: ({ signal }) => getFlashcard(id as string, signal),
    enabled: Boolean(id),
  });
}

export function useDueFlashcards(options?: {
  enabled?: boolean;
}): UseQueryResult<FlashcardDueResponse, ApiError> {
  return useQuery<FlashcardDueResponse, ApiError>({
    queryKey: flashcardDueKey(),
    queryFn: ({ signal }) => listDueFlashcards(signal),
    // Refetch when the window regains focus so the badge reflects newly
    // due cards after the tab has been idle. Stale time keeps the
    // periodic refetch cheap.
    refetchOnWindowFocus: true,
    staleTime: 30_000,
    enabled: options?.enabled ?? true,
  });
}

export function useCreateFlashcard() {
  const qc = useQueryClient();
  return useMutation<Flashcard, ApiError, FlashcardCreateInput>({
    mutationFn: createFlashcard,
    onSuccess: (card) => {
      qc.setQueryData(flashcardDetailKey(card.id), card);
      void invalidateAll(qc);
    },
  });
}

export function useUpdateFlashcard(id: string) {
  const qc = useQueryClient();
  return useMutation<Flashcard, ApiError, FlashcardUpdateInput>({
    mutationFn: (input) => updateFlashcard(id, input),
    onSuccess: (card) => {
      qc.setQueryData(flashcardDetailKey(card.id), card);
      void invalidateAll(qc);
    },
  });
}

interface ReviewVars {
  id: string;
  outcome: ReviewOutcome;
}

export function useReviewFlashcard() {
  const qc = useQueryClient();
  return useMutation<Flashcard, ApiError, ReviewVars>({
    mutationFn: ({ id, outcome }) => reviewFlashcard(id, outcome),
    onSuccess: (card) => {
      qc.setQueryData(flashcardDetailKey(card.id), card);
      void invalidateAll(qc);
    },
  });
}

interface ArchiveVars {
  id: string;
  archived: boolean;
}

export function useArchiveFlashcard() {
  const qc = useQueryClient();
  return useMutation<Flashcard, ApiError, ArchiveVars>({
    mutationFn: ({ id, archived }) => archiveFlashcard(id, archived),
    onSuccess: (card) => {
      qc.setQueryData(flashcardDetailKey(card.id), card);
      void invalidateAll(qc);
    },
  });
}

export function useDeleteFlashcard() {
  const qc = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: deleteFlashcard,
    onSuccess: (_void, id) => {
      qc.removeQueries({ queryKey: flashcardDetailKey(id) });
      void invalidateAll(qc);
    },
  });
}

export function useGenerateFlashcardAnswer() {
  return useMutation<GenerateAnswerResponse, ApiError, string>({
    mutationFn: generateFlashcardAnswer,
  });
}

export function flashcardStatsKey(windowDays?: number) {
  return [...FLASHCARDS_KEY, "stats", windowDays ?? 7] as const;
}

export function useFlashcardStats(
  windowDays: 7 | 30 = 7,
): UseQueryResult<FlashcardStatsResponse, ApiError> {
  return useQuery<FlashcardStatsResponse, ApiError>({
    queryKey: flashcardStatsKey(windowDays),
    queryFn: ({ signal }) => getFlashcardStats(windowDays, signal),
    staleTime: 60_000,
  });
}

export function flashcardTagsKey() {
  return [...FLASHCARDS_KEY, "tags"] as const;
}

export function useFlashcardTags(): UseQueryResult<FlashcardTagsResponse, ApiError> {
  return useQuery<FlashcardTagsResponse, ApiError>({
    queryKey: flashcardTagsKey(),
    queryFn: ({ signal }) => getFlashcardTags(signal),
    staleTime: 30_000,
  });
}
