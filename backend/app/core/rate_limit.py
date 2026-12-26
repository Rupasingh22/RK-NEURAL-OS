"""Phase 9/10 thread-safe sliding-window API rate limiter with real Redis backend & fallback.

When REDIS_URL is configured and reachable, uses an atomic Redis sorted-set sliding
window shared across multiple workers. If Redis is unconfigured or fails/times out,
falls back cleanly to the in-process sliding-window limiter.
"""

from __future__ import annotations

from collections import defaultdict, deque
import logging
import threading
import time
from uuid import uuid4

logger = logging.getLogger(__name__)


class SlidingWindowRateLimiter:
    """Tracks per-key request timestamps within a rolling window (Redis or in-process)."""

    def __init__(self, redis_url: str | None = None) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._redis_url = redis_url
        self._redis_client = None
        self.backend: str = "in_process_memory"
        if redis_url:
            self._init_redis(redis_url)

    def _init_redis(self, redis_url: str) -> None:
        try:
            import redis  # type: ignore[import-untyped]

            client = redis.Redis.from_url(
                redis_url,
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
                decode_responses=True,
            )
            client.ping()
            self._redis_client = client
            self.backend = "redis_sliding_window"
        except Exception as exc:
            logger.warning("Redis unavailable for rate limiting (%s); using in-process fallback.", exc)
            self._redis_client = None
            self.backend = "in_process_memory"

    def _check_redis(
        self, key: str, limit: int, window_seconds: float
    ) -> tuple[bool, int, int]:
        client = self._redis_client
        now = time.time()
        cutoff = now - window_seconds
        redis_key = f"rk_neural:rl:{key}"
        member = f"{now:.6f}:{uuid4().hex[:8]}"

        pipe = client.pipeline(transaction=True)
        pipe.zremrangebyscore(redis_key, 0, cutoff)
        pipe.zcard(redis_key)
        _, current_count = pipe.execute()

        if int(current_count) >= limit:
            oldest_rows = client.zrange(redis_key, 0, 0, withscores=True)
            oldest_ts = float(oldest_rows[0][1]) if oldest_rows else now
            retry_after = max(1, int(window_seconds - (now - oldest_ts)) + 1)
            return False, 0, retry_after

        pipe = client.pipeline(transaction=True)
        pipe.zadd(redis_key, {member: now})
        pipe.expire(redis_key, max(1, int(window_seconds) + 1))
        pipe.execute()
        remaining = max(0, limit - int(current_count) - 1)
        return True, remaining, 0

    def check(
        self, key: str, limit: int, window_seconds: float = 60.0
    ) -> tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        if self._redis_client is not None:
            try:
                return self._check_redis(key, limit, window_seconds)
            except Exception as exc:
                logger.warning("Redis rate-limit check failed (%s); falling back in-process.", exc)
                self.backend = "in_process_fallback"

        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                oldest = bucket[0]
                retry_after = max(1, int(window_seconds - (now - oldest)) + 1)
                return False, 0, retry_after
            bucket.append(now)
            remaining = max(0, limit - len(bucket))
            return True, remaining, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
        if self._redis_client is not None:
            try:
                for key in self._redis_client.scan_iter(match="rk_neural:rl:*"):
                    self._redis_client.delete(key)
            except Exception:
                pass


rate_limiter = SlidingWindowRateLimiter()
