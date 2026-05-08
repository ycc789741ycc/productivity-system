export interface UserPublic {
  id: string;
  username: string;
  created_at: string;
}

export interface SessionView {
  created_at: string;
  last_seen_at: string;
  expires_at: string;
}

export interface CurrentSessionResponse {
  session: SessionView;
  user: UserPublic;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface RegisterRequest {
  username: string;
  password: string;
}

export const USERNAME_PATTERN = /^[a-zA-Z0-9_.@-]+$/;
export const USERNAME_MIN = 3;
export const USERNAME_MAX = 64;
export const PASSWORD_MIN = 8;
