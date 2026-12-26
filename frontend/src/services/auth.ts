import {
  apiRequest,
  clearStoredTokens,
  getStoredTokens,
  setStoredTokens,
} from "./apiClient";
import type { AuthSession, UserProfile } from "../types/platform";

export interface RegisterPayload {
  email: string;
  full_name: string;
  organization?: string;
  password: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export async function registerUser(
  payload: RegisterPayload
): Promise<AuthSession> {
  const session = await apiRequest<AuthSession>("/auth/register", {
    method: "POST",
    body: payload,
    auth: false,
  });
  setStoredTokens(session.tokens);
  return session;
}

export async function loginUser(payload: LoginPayload): Promise<AuthSession> {
  const session = await apiRequest<AuthSession>("/auth/login", {
    method: "POST",
    body: payload,
    auth: false,
  });
  setStoredTokens(session.tokens);
  return session;
}

export async function fetchCurrentUser(): Promise<UserProfile> {
  return apiRequest<UserProfile>("/auth/me");
}

export async function logoutUser(): Promise<void> {
  const { refreshToken } = getStoredTokens();
  try {
    await apiRequest<{ message: string }>("/auth/logout", {
      method: "POST",
      body: { refresh_token: refreshToken },
    });
  } finally {
    clearStoredTokens();
  }
}
