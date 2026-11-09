import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import {
  createApiToken,
  deleteApiToken,
  getApiTokens,
  getProviderModels,
  getUserSettings,
  updateUserSettings,
} from "./api";
import type {
  ApiToken,
  ApiTokenCreate,
  CatalogProvider,
  CreatedApiToken,
  ProviderModels,
  UserSettings,
  UserSettingsUpdate,
} from "./types";
import { useDebouncedValue } from "./useDebouncedValue";

const SETTINGS_KEY = ["user-settings"] as const;
const PROVIDER_MODELS_KEY = ["provider-models"] as const;
const API_TOKENS_KEY = ["api-tokens"] as const;

// Wait for the user to stop typing a key before asking the provider.
export const API_KEY_DEBOUNCE_MS = 500;
// A typed key is part of the query key; drop it from memory soon after use.
const PROVIDER_MODELS_CACHE_MS = 60_000;

export function userSettingsKey() {
  return SETTINGS_KEY;
}

export function useUserSettings(): UseQueryResult<UserSettings, ApiError> {
  return useQuery<UserSettings, ApiError>({
    queryKey: SETTINGS_KEY,
    queryFn: ({ signal }) => getUserSettings(signal),
  });
}

export function useUpdateUserSettings() {
  const qc = useQueryClient();
  return useMutation<UserSettings, ApiError, UserSettingsUpdate>({
    mutationFn: updateUserSettings,
    onSuccess: (settings) => {
      qc.setQueryData<UserSettings>(SETTINGS_KEY, settings);
      // The news pages render an "AI provider" notice that depends on the
      // server's view of the effective provider — invalidate to refresh.
      void qc.invalidateQueries({ queryKey: ["news"] });
      // A saved key or provider changes which list the server returns.
      void qc.invalidateQueries({ queryKey: PROVIDER_MODELS_KEY });
    },
  });
}

export interface ProviderModelsState {
  query: UseQueryResult<ProviderModels, ApiError>;
  refresh: UseMutationResult<ProviderModels, ApiError, void>;
}

/**
 * The selected provider's current model list. Uses `apiKey` (typed, not
 * yet saved) once it stops changing, else the saved/server key. Disabled
 * when `provider` is null (vLLM, server default, or none).
 */
export function useProviderModels(
  provider: CatalogProvider | null,
  apiKey: string,
): ProviderModelsState {
  const qc = useQueryClient();
  const typedKey = useDebouncedValue(apiKey.trim(), API_KEY_DEBOUNCE_MS);
  const queryKey = [...PROVIDER_MODELS_KEY, provider, typedKey] as const;

  const query = useQuery<ProviderModels, ApiError>({
    queryKey,
    enabled: provider !== null,
    queryFn: ({ signal }) =>
      getProviderModels(
        { provider: provider as CatalogProvider, api_key: typedKey || undefined },
        signal,
      ),
    staleTime: PROVIDER_MODELS_CACHE_MS,
    gcTime: PROVIDER_MODELS_CACHE_MS,
  });

  const refresh = useMutation<ProviderModels, ApiError, void>({
    mutationFn: () =>
      getProviderModels({
        provider: provider as CatalogProvider,
        api_key: typedKey || undefined,
        is_refresh: true,
      }),
    onSuccess: (models) => qc.setQueryData<ProviderModels>(queryKey, models),
  });

  return { query, refresh };
}

export function useApiTokens(): UseQueryResult<ApiToken[], ApiError> {
  return useQuery<ApiToken[], ApiError>({
    queryKey: API_TOKENS_KEY,
    queryFn: ({ signal }) => getApiTokens(signal),
  });
}

export function useCreateApiToken() {
  const qc = useQueryClient();
  return useMutation<CreatedApiToken, ApiError, ApiTokenCreate>({
    mutationFn: createApiToken,
    onSuccess: () => void qc.invalidateQueries({ queryKey: API_TOKENS_KEY }),
  });
}

export function useDeleteApiToken() {
  const qc = useQueryClient();
  return useMutation<void, ApiError, string>({
    mutationFn: deleteApiToken,
    onSuccess: () => void qc.invalidateQueries({ queryKey: API_TOKENS_KEY }),
  });
}
