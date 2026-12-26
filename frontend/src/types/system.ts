export interface HealthCheckResponse {
  status: "healthy";
  service: string;
  version: string;
  environment: string;
  database?: "connected" | "unavailable";
  timestamp: string;
}

export type BackendConnectionState =
  | { kind: "loading" }
  | { kind: "connected"; data: HealthCheckResponse; checkedAt: string }
  | { kind: "error"; message: string; checkedAt: string };
