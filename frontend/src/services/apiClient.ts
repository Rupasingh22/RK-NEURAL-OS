import { envConfig } from "../config/env";
import type { AuthSession, TokenPair } from "../types/platform";

const ACCESS_TOKEN_KEY = "rk_neural_access_token";
const REFRESH_TOKEN_KEY = "rk_neural_refresh_token";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function getStoredTokens(): {
  accessToken: string | null;
  refreshToken: string | null;
} {
  return {
    accessToken: window.localStorage.getItem(ACCESS_TOKEN_KEY),
    refreshToken: window.localStorage.getItem(REFRESH_TOKEN_KEY),
  };
}

export function setStoredTokens(tokens: TokenPair): void {
  window.localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
  window.localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
}

export function clearStoredTokens(): void {
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
}

let refreshPromise: Promise<string | null> | null = null;
let onUnauthorizedCallback: (() => void) | null = null;

export function registerUnauthorizedHandler(handler: () => void): void {
  onUnauthorizedCallback = handler;
}

async function performRefresh(): Promise<string | null> {
  const { refreshToken } = getStoredTokens();
  if (!refreshToken) {
    return null;
  }

  try {
    const response = await fetch(`${envConfig.apiBaseUrl}/api/v1/auth/refresh`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });

    if (!response.ok) {
      clearStoredTokens();
      onUnauthorizedCallback?.();
      return null;
    }

    const session = (await response.json()) as AuthSession;
    setStoredTokens(session.tokens);
    return session.tokens.access_token;
  } catch {
    return null;
  }
}

async function getRefreshedAccessToken(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = performRefresh().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  auth?: boolean;
  signal?: AbortSignal;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const { method = "GET", body, auth = true, signal } = options;
  const url = `${envConfig.apiBaseUrl}/api/v1${path}`;

  const buildHeaders = (token: string | null): HeadersInit => {
    const headers: Record<string, string> = {
      Accept: "application/json",
    };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    if (auth && token) {
      headers.Authorization = `Bearer ${token}`;
    }
    return headers;
  };

  let { accessToken } = getStoredTokens();
  let response = await fetch(url, {
    method,
    headers: buildHeaders(accessToken),
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });

  if (response.status === 401 && auth) {
    const newAccessToken = await getRefreshedAccessToken();
    if (newAccessToken) {
      accessToken = newAccessToken;
      response = await fetch(url, {
        method,
        headers: buildHeaders(accessToken),
        body: body !== undefined ? JSON.stringify(body) : undefined,
        signal,
      });
    } else {
      clearStoredTokens();
      onUnauthorizedCallback?.();
    }
  }

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let code = "http_error";
    try {
      const errJson = (await response.json()) as {
        detail?: string;
        code?: string;
      };
      if (typeof errJson.detail === "string") {
        message = errJson.detail;
      }
      if (typeof errJson.code === "string") {
        code = errJson.code;
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(message, response.status, code);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}
