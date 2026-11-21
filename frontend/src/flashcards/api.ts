import { apiRequest } from "../api/client";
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

const BASE = "/api/v1/flashcards";

interface ListParams extends FlashcardListFilters {
  cursor?: string | null;
  limit?: number;
}

export async function listFlashcards(
  params: ListParams = {},
  signal?: AbortSignal,
): Promise<FlashcardListResponse> {
  return apiRequest<FlashcardListResponse>(BASE, {
    query: {
      archived: params.archived,
      tag: params.tag || undefined,
      q: params.q || undefined,
      cursor: params.cursor,
      limit: params.limit,
    },
    signal,
  });
}

export async function listDueFlashcards(signal?: AbortSignal): Promise<FlashcardDueResponse> {
  return apiRequest<FlashcardDueResponse>(`${BASE}/due`, { signal });
}

export async function getFlashcard(id: string, signal?: AbortSignal): Promise<Flashcard> {
  return apiRequest<Flashcard>(`${BASE}/${id}`, { signal });
}

export async function createFlashcard(input: FlashcardCreateInput): Promise<Flashcard> {
  return apiRequest<Flashcard>(BASE, { method: "POST", body: input });
}

export async function updateFlashcard(id: string, input: FlashcardUpdateInput): Promise<Flashcard> {
  return apiRequest<Flashcard>(`${BASE}/${id}`, { method: "PATCH", body: input });
}

export async function reviewFlashcard(id: string, outcome: ReviewOutcome): Promise<Flashcard> {
  return apiRequest<Flashcard>(`${BASE}/${id}/review`, {
    method: "POST",
    body: { outcome },
  });
}

export async function archiveFlashcard(id: string, archived: boolean): Promise<Flashcard> {
  return apiRequest<Flashcard>(`${BASE}/${id}/archive`, {
    method: "PUT",
    body: { archived },
  });
}

export async function deleteFlashcard(id: string): Promise<void> {
  await apiRequest<void>(`${BASE}/${id}`, { method: "DELETE" });
}

export async function generateFlashcardAnswer(front: string): Promise<GenerateAnswerResponse> {
  return apiRequest<GenerateAnswerResponse>(`${BASE}/generate-answer`, {
    method: "POST",
    body: { front },
  });
}

export async function getFlashcardStats(
  days?: number,
  signal?: AbortSignal,
): Promise<FlashcardStatsResponse> {
  return apiRequest<FlashcardStatsResponse>(`${BASE}/stats`, {
    query: days !== undefined ? { days } : undefined,
    signal,
  });
}

export async function getFlashcardTags(signal?: AbortSignal): Promise<FlashcardTagsResponse> {
  return apiRequest<FlashcardTagsResponse>(`${BASE}/tags`, { signal });
}
