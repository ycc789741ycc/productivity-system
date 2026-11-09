import { apiRequest } from "../api/client";
import type {
  ProviderModels,
  ProviderModelsRequest,
  UserSettings,
  UserSettingsUpdate,
} from "./types";

const BASE = "/api/v1/user/settings";

export async function getUserSettings(signal?: AbortSignal): Promise<UserSettings> {
  return apiRequest<UserSettings>(BASE, { signal });
}

export async function updateUserSettings(input: UserSettingsUpdate): Promise<UserSettings> {
  return apiRequest<UserSettings>(BASE, { method: "PATCH", body: input });
}

// POST so an unsaved API key travels in the body, never in the URL.
export async function getProviderModels(
  input: ProviderModelsRequest,
  signal?: AbortSignal,
): Promise<ProviderModels> {
  return apiRequest<ProviderModels>(`${BASE}/models`, { method: "POST", body: input, signal });
}
