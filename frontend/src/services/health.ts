import { envConfig } from "../config/env";
import type { HealthCheckResponse } from "../types/system";

export async function fetchBackendHealth(
  signal?: AbortSignal
): Promise<HealthCheckResponse> {
  const endpoint = `${envConfig.apiBaseUrl}/api/v1/health`;
  const response = await fetch(endpoint, {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    signal,
  });

  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }

  return (await response.json()) as HealthCheckResponse;
}
