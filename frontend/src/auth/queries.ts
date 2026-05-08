import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";

import { ApiError } from "../api/client";
import { getCurrentSession, login, logout, register } from "./api";
import type { CurrentSessionResponse, LoginRequest, RegisterRequest } from "./types";

export const SESSION_KEY = ["session", "current"] as const;

export function useCurrentSession(): UseQueryResult<CurrentSessionResponse | null, ApiError> {
  return useQuery<CurrentSessionResponse | null, ApiError>({
    queryKey: SESSION_KEY,
    queryFn: async ({ signal }) => {
      try {
        return await getCurrentSession(signal);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) return null;
        throw err;
      }
    },
    retry: false,
    staleTime: 30_000,
  });
}

export function useLogin() {
  const qc = useQueryClient();
  return useMutation<CurrentSessionResponse, ApiError, LoginRequest>({
    mutationFn: login,
    onSuccess: (data) => {
      qc.setQueryData(SESSION_KEY, data);
    },
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation<void, ApiError, void>({
    mutationFn: logout,
    onSuccess: () => {
      qc.setQueryData(SESSION_KEY, null);
      qc.clear();
    },
  });
}

export function useRegister() {
  const qc = useQueryClient();
  return useMutation<CurrentSessionResponse, ApiError, RegisterRequest>({
    mutationFn: register,
    onSuccess: (data) => {
      qc.setQueryData(SESSION_KEY, data);
    },
  });
}
