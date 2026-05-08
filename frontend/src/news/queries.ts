import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import {
  createNewsSubscription,
  deleteNewsSubscription,
  generateNewsDigest,
  getDefaultDigestPrompt,
  getNewsDigest,
  getNewsSubscription,
  listNewsSubscriptions,
  patchNewsSubscription,
  refreshNewsSubscription,
} from "./api";
import type {
  NewsDigest,
  NewsRefreshResponse,
  NewsSubscription,
  NewsSubscriptionCreateInput,
  NewsSubscriptionDetailResponse,
  NewsSubscriptionListResponse,
  NewsSubscriptionUpdateInput,
} from "./types";

const NEWS_KEY = ["news"] as const;

export function newsListKey() {
  return [...NEWS_KEY, "list"] as const;
}

export function newsDetailKey(id: string) {
  return [...NEWS_KEY, "detail", id] as const;
}

export function useNewsSubscriptionList(): UseQueryResult<NewsSubscriptionListResponse, ApiError> {
  return useQuery<NewsSubscriptionListResponse, ApiError>({
    queryKey: newsListKey(),
    queryFn: ({ signal }) => listNewsSubscriptions(signal),
  });
}

export function useNewsSubscription(
  id: string | undefined,
): UseQueryResult<NewsSubscriptionDetailResponse, ApiError> {
  return useQuery<NewsSubscriptionDetailResponse, ApiError>({
    queryKey: newsDetailKey(id ?? ""),
    queryFn: ({ signal }) => getNewsSubscription(id as string, signal),
    enabled: Boolean(id),
  });
}

function invalidateAll(qc: ReturnType<typeof useQueryClient>) {
  return qc.invalidateQueries({ queryKey: NEWS_KEY });
}

export function useCreateNewsSubscription() {
  const qc = useQueryClient();
  return useMutation<NewsSubscription, ApiError, NewsSubscriptionCreateInput>({
    mutationFn: createNewsSubscription,
    onSuccess: () => {
      void invalidateAll(qc);
    },
  });
}

export function useDeleteNewsSubscription() {
  const qc = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: deleteNewsSubscription,
    onSuccess: (_void, id) => {
      qc.removeQueries({ queryKey: newsDetailKey(id) });
      void invalidateAll(qc);
    },
  });
}

export function useRefreshNewsSubscription() {
  const qc = useQueryClient();
  return useMutation<NewsRefreshResponse, ApiError, string>({
    mutationFn: refreshNewsSubscription,
    onSuccess: () => {
      void invalidateAll(qc);
    },
  });
}

interface PatchSubVars {
  id: string;
  input: NewsSubscriptionUpdateInput;
}

export function usePatchNewsSubscription() {
  const qc = useQueryClient();
  return useMutation<NewsSubscription, ApiError, PatchSubVars>({
    mutationFn: ({ id, input }) => patchNewsSubscription(id, input),
    onSuccess: () => {
      void invalidateAll(qc);
    },
  });
}

export function newsDigestKey() {
  return [...NEWS_KEY, "digest"] as const;
}

export function defaultDigestPromptKey() {
  return [...NEWS_KEY, "digest-default-prompt"] as const;
}

export function useNewsDigest(): UseQueryResult<NewsDigest | null, ApiError> {
  return useQuery<NewsDigest | null, ApiError>({
    queryKey: newsDigestKey(),
    queryFn: ({ signal }) => getNewsDigest(signal),
  });
}

export function useDefaultDigestPrompt(): UseQueryResult<string, ApiError> {
  return useQuery<string, ApiError>({
    queryKey: defaultDigestPromptKey(),
    queryFn: ({ signal }) => getDefaultDigestPrompt(signal),
    staleTime: Infinity,
  });
}

export function useGenerateNewsDigest() {
  const qc = useQueryClient();
  return useMutation<NewsDigest, ApiError, void>({
    mutationFn: () => generateNewsDigest(),
    onSuccess: (digest) => {
      qc.setQueryData(newsDigestKey(), digest);
    },
  });
}
