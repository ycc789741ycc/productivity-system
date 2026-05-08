import { apiRequest } from "../api/client";
import type { CurrentSessionResponse, LoginRequest, RegisterRequest } from "./types";

const SESSIONS = "/api/v1/sessions";
const USERS = "/api/v1/users";

export async function login(payload: LoginRequest): Promise<CurrentSessionResponse> {
  return apiRequest<CurrentSessionResponse>(SESSIONS, { method: "POST", body: payload });
}

export async function getCurrentSession(signal?: AbortSignal): Promise<CurrentSessionResponse> {
  return apiRequest<CurrentSessionResponse>(`${SESSIONS}/current`, { signal });
}

export async function logout(): Promise<void> {
  await apiRequest<void>(`${SESSIONS}/current`, { method: "DELETE" });
}

export async function register(payload: RegisterRequest): Promise<CurrentSessionResponse> {
  return apiRequest<CurrentSessionResponse>(USERS, { method: "POST", body: payload });
}
