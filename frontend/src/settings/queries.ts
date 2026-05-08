import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import { getUserSettings, updateUserSettings } from "./api";
import type { UserSettings, UserSettingsUpdate } from "./types";

const SETTINGS_KEY = ["user-settings"] as const;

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
    },
  });
}
