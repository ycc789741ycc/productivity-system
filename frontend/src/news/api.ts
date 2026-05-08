import { apiRequest } from "../api/client";
import type {
  NewsDigest,
  NewsRefreshResponse,
  NewsSubscription,
  NewsSubscriptionCreateInput,
  NewsSubscriptionDetailResponse,
  NewsSubscriptionListResponse,
  NewsSubscriptionUpdateInput,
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

export async function patchNewsSubscription(
  id: string,
  input: NewsSubscriptionUpdateInput,
): Promise<NewsSubscription> {
  return apiRequest<NewsSubscription>(`${BASE}/subscriptions/${id}`, {
    method: "PATCH",
    body: input,
  });
}

export async function refreshNewsSubscription(id: string): Promise<NewsRefreshResponse> {
  return apiRequest<NewsRefreshResponse>(`${BASE}/subscriptions/${id}/refresh`, {
    method: "POST",
  });
}

export async function getNewsDigest(signal?: AbortSignal): Promise<NewsDigest | null> {
  return apiRequest<NewsDigest | null>(`${BASE}/digest`, { signal });
}

export async function generateNewsDigest(): Promise<NewsDigest> {
  return apiRequest<NewsDigest>(`${BASE}/digest`, { method: "POST" });
}

export async function getDefaultDigestPrompt(signal?: AbortSignal): Promise<string> {
  return apiRequest<string>(`${BASE}/digest/default-prompt`, { signal });
}
