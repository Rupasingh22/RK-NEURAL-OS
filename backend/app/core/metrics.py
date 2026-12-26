"""Phase 9 real-time operational metrics and security event recorder."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import threading
from typing import Any


class OperationalMetrics:
    """Bounded in-memory telemetry for latency percentiles and security events."""

    def __init__(self, max_latencies: int = 500, max_events: int = 100) -> None:
        self._lock = threading.Lock()
        self._started_at = datetime.now(timezone.utc)
        self._latencies: deque[float] = deque(maxlen=max_latencies)
        self._security_events: deque[dict[str, Any]] = deque(maxlen=max_events)
        self._total_requests = 0
        self._error_4xx = 0
        self._error_5xx = 0
        self._rate_limited = 0
        self._prompt_injections_flagged = 0

    def record_request(self, status_code: int, duration_ms: float) -> None:
        with self._lock:
            self._total_requests += 1
            self._latencies.append(duration_ms)
            if status_code == 429:
                self._rate_limited += 1
                self._error_4xx += 1
            elif 400 <= status_code < 500:
                self._error_4xx += 1
            elif status_code >= 500:
                self._error_5xx += 1

    def record_security_event(
        self,
        event_type: str,
        severity: str,
        summary: str,
        path: str | None = None,
    ) -> None:
        with self._lock:
            if event_type == "prompt_injection_flagged":
                self._prompt_injections_flagged += 1
            self._security_events.appendleft(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event_type": event_type,
                    "severity": severity,
                    "summary": summary[:240],
                    "path": path,
                }
            )

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            sorted_lat = sorted(self._latencies)
            n = len(sorted_lat)
            avg_ms = round(sum(sorted_lat) / n, 2) if n else 0.0
            p50_ms = round(sorted_lat[n // 2], 2) if n else 0.0
            p95_idx = min(n - 1, int(n * 0.95)) if n else 0
            p95_ms = round(sorted_lat[p95_idx], 2) if n else 0.0
            max_ms = round(sorted_lat[-1], 2) if n else 0.0
            uptime_seconds = int(
                (datetime.now(timezone.utc) - self._started_at).total_seconds()
            )
            return {
                "uptime_seconds": uptime_seconds,
                "total_requests": self._total_requests,
                "error_4xx": self._error_4xx,
                "error_5xx": self._error_5xx,
                "rate_limited_count": self._rate_limited,
                "prompt_injections_flagged": self._prompt_injections_flagged,
                "latency_ms": {
                    "samples": n,
                    "avg": avg_ms,
                    "p50": p50_ms,
                    "p95": p95_ms,
                    "max": max_ms,
                },
                "recent_security_events": list(self._security_events)[:25],
            }

    def reset(self) -> None:
        with self._lock:
            self._latencies.clear()
            self._security_events.clear()
            self._total_requests = 0
            self._error_4xx = 0
            self._error_5xx = 0
            self._rate_limited = 0
            self._prompt_injections_flagged = 0


metrics = OperationalMetrics()
