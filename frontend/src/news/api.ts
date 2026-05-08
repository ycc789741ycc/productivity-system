import { apiRequest } from "../api/client";
import type {
  NewsRefreshResponse,
  NewsSubscriptionCreateInput,
  NewsSubscriptionDetailResponse,
  NewsSubscriptionListResponse,
  NewsSubscription,
} from "./types";

const BASE = "/api/v1/news";

export async function listNewsSubscriptions(
  signal?: AbortSignal,
): Promise<NewsSubscriptionListResponse> {
  return apiRequest<NewsSubscriptionListResponse>(`${BASE}/subscriptions`, { signal });
}

export async function getNewsSubscription(
  id: string,
  signal?: AbortSignal,
): Promise<NewsSubscriptionDetailResponse> {
  return apiRequest<NewsSubscriptionDetailResponse>(`${BASE}/subscriptions/${id}`, { signal });
}

export async function createNewsSubscription(
  input: NewsSubscriptionCreateInput,
): Promise<NewsSubscription> {
  return apiRequest<NewsSubscription>(`${BASE}/subscriptions`, {
    method: "POST",
    body: input,
  });
}

export async function deleteNewsSubscription(id: string): Promise<void> {
  await apiRequest<void>(`${BASE}/subscriptions/${id}`, { method: "DELETE" });
}

export async function refreshNewsSubscription(id: string): Promise<NewsRefreshResponse> {
  return apiRequest<NewsRefreshResponse>(`${BASE}/subscriptions/${id}/refresh`, {
    method: "POST",
  });
}
