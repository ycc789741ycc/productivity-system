export type ProviderChoice = "claude" | "openai" | "none";

export interface UserSettings {
  news_ai_enabled: boolean;
  news_ai_provider: ProviderChoice | null;
  news_ai_model: string | null;
  effective_provider: ProviderChoice;
  effective_model: string | null;
  api_key_configured: boolean;
  api_key_last4: string | null;
  available_models: Partial<Record<Exclude<ProviderChoice, "none">, string[]>>;
  digest_prompt: string | null;
  updated_at: string | null;
}

export interface UserSettingsUpdate {
  news_ai_enabled?: boolean;
  news_ai_provider?: ProviderChoice | null;
  news_ai_model?: string | null;
  api_key?: string;
  digest_prompt?: string;
}
