import { apiRequest } from "../api/client";
import type { UserSettings, UserSettingsUpdate } from "./types";

const BASE = "/api/v1/user/settings";

export async function getUserSettings(signal?: AbortSignal): Promise<UserSettings> {
  return apiRequest<UserSettings>(BASE, { signal });
}

export async function updateUserSettings(input: UserSettingsUpdate): Promise<UserSettings> {
  return apiRequest<UserSettings>(BASE, { method: "PATCH", body: input });
}
