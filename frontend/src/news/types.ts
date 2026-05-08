export type NewsAIProvider = "claude" | "openai" | "none";

export interface NewsSubscription {
  id: string;
  name: string;
  source_url: string;
  max_articles: number;
  created_at: string;
  updated_at: string;
  last_fetched_at: string | null;
  last_error: string | null;
}

export interface NewsPost {
  id: string;
  subscription_id: string;
  url: string;
  title: string;
  excerpt: string | null;
  summary_bullets: string[];
  published_at: string | null;
  fetched_at: string;
}

export interface NewsSubscriptionListResponse {
  items: NewsSubscription[];
  ai_provider: NewsAIProvider;
  ai_model: string | null;
}

export interface NewsSubscriptionDetailResponse {
  subscription: NewsSubscription;
  posts: NewsPost[];
  ai_provider: NewsAIProvider;
  ai_model: string | null;
}

export interface NewsRefreshResponse {
  subscription_id: string;
  new_post_count: number;
  skipped_count: number;
  error: string | null;
}

export interface NewsSubscriptionCreateInput {
  name: string;
  source_url: string;
  max_articles?: number;
}

export interface NewsSubscriptionUpdateInput {
  name?: string;
  max_articles?: number;
}

export interface NewsDigest {
  content: string;
  generated_at: string;
  prompt: string;
  is_default_prompt: boolean;
}
