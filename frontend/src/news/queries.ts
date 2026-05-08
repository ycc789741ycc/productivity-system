import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import {
  createNewsSubscription,
  deleteNewsSubscription,
  getNewsSubscription,
  listNewsSubscriptions,
  refreshNewsSubscription,
} from "./api";
import type {
  NewsRefreshResponse,
  NewsSubscription,
  NewsSubscriptionCreateInput,
  NewsSubscriptionDetailResponse,
  NewsSubscriptionListResponse,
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
