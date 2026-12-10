"""
Configurable in-memory sliding-window rate limiter for Clean Bengaluru API.

Note: In multi-worker / multi-instance deployments without a shared store (e.g., Redis),
rate limits are enforced per worker process. Set RATE_LIMIT_ENABLED=false to disable
explicitly in controlled test harnesses if needed.
"""

from __future__ import annotations
from collections import defaultdict, deque
import os
import threading
import time
from fastapi import HTTPException, Request


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def is_enabled(self) -> bool:
        return os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}

    def check(self, key: str, max_requests: int, window_seconds: int) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        if not self.is_enabled() or max_requests <= 0 or window_seconds <= 0:
            return True, 0

        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(round(dq[0] + window_seconds - now)))
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def client_ip_from_request(request: Request | None) -> str:
    if request is None:
        return "unknown"
    fwd = request.headers.get("X-Forwarded-For")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(
    request: Request | None,
    scope: str,
    env_limit_var: str,
    default_limit: int,
    window_seconds: int = 60,
    subject: str | None = None,
) -> None:
    limit = int(os.getenv(env_limit_var, str(default_limit)))
    ident = subject or client_ip_from_request(request)
    allowed, retry_after = rate_limiter.check(f"{scope}:{ident}", limit, window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded for {scope}. Please retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )
