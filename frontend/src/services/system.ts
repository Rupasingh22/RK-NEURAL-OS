import { apiRequest } from "./apiClient";

export interface SecurityEvent {
  timestamp: string;
  event_type: string;
  severity: string;
  summary: string;
  path: string | null;
}

export interface SystemMetricsResponse {
  uptime_seconds: number;
  total_requests: number;
  error_4xx: number;
  error_5xx: number;
  rate_limited_count: number;
  prompt_injections_flagged: number;
  latency_ms: {
    samples: number;
    avg: number;
    p50: number;
    p95: number;
    max: number;
  };
  recent_security_events: SecurityEvent[];
  security_controls: {
    security_headers_enabled: boolean;
    rate_limit_enabled: boolean;
    rate_limit_auth_per_minute: number;
    rate_limit_api_per_minute: number;
    prompt_injection_screening: boolean;
    jwt_algorithm: string;
    cors_origins_count: number;
  };
  database_pool: {
    pool_size: number;
    max_overflow: number;
    pool_recycle_seconds: number;
    pool_timeout_seconds: number;
  };
}

export async function fetchSystemMetrics(): Promise<SystemMetricsResponse> {
  return apiRequest<SystemMetricsResponse>("/system/metrics");
}
