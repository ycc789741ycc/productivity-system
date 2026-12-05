export type ProviderChoice = "claude" | "openai" | "vllm" | "none";
// Providers whose current models the backend can list from their API.
export type CatalogProvider = "claude" | "openai";

export interface UserSettings {
  news_ai_enabled: boolean;
  news_ai_provider: ProviderChoice | null;
  news_ai_model: string | null;
  // Only meaningful when news_ai_provider === "vllm"; null otherwise.
  news_ai_base_url: string | null;
  effective_provider: ProviderChoice;
  effective_model: string | null;
  api_key_configured: boolean;
  api_key_last4: string | null;
  available_models: Partial<Record<Exclude<ProviderChoice, "none">, string[]>>;
  // Model each provider uses when news_ai_model is unset.
  default_models: Partial<Record<CatalogProvider, string>>;
  /** Estimated hours per normal week; null = not set. */
  weekly_capacity_hours: number | null;
  /** Weeks each new sprint lasts; null = not set, which means one. */
  sprint_length_weeks: number | null;
  updated_at: string | null;
}

export interface UserSettingsUpdate {
  news_ai_enabled?: boolean;
  news_ai_provider?: ProviderChoice | null;
  news_ai_model?: string | null;
  news_ai_base_url?: string | null;
  api_key?: string;
  weekly_capacity_hours?: number | null;
  sprint_length_weeks?: number | null;
}

export interface ProviderModelsRequest {
  provider: CatalogProvider;
  // A key typed into the form but not saved yet; used once, never stored.
  api_key?: string;
  is_refresh?: boolean;
}

export interface ProviderModels {
  provider: CatalogProvider;
  // Never empty; newest/recommended first.
  models: string[];
  default_model: string;
  source: "live" | "cache" | "fallback";
  // Set when a live lookup was attempted and failed.
  error: string | null;
}

export type ApiTokenScope =
  | "flashcards:create"
  | "flashcards:tags:read"
  | "tickets:read"
  | "tickets:write"
  | "learn:read"
  | "learn:write"
  | "learn:evaluate"
  | "knowledge:read"
  | "knowledge:write";

export interface ApiToken {
  id: string;
  name: string;
  // The first characters of the secret, enough to tell tokens apart.
  token_prefix: string;
  scopes: ApiTokenScope[];
  created_at: string;
  last_used_at: string | null;
}

// Returned once, by the create call; the secret is never shown again.
export interface CreatedApiToken extends ApiToken {
  token: string;
}

export interface ApiTokenCreate {
  name: string;
  scopes: ApiTokenScope[];
}
