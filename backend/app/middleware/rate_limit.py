"""Best-effort per-client rate limiting for serverless deployments."""
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class ApiRateLimitMiddleware(BaseHTTPMiddleware):
    LIMITS = {
        "/moderate": (120, 60),
        "/security/": (90, 60),
        "/telegram/": (90, 60),
    }

    def __init__(self, app):
        super().__init__(app)
        self._hits = defaultdict(deque)

    async def dispatch(self, request, call_next):
        if request.method != "POST":
            return await call_next(request)

        path = request.url.path
        policy = next((value for prefix, value in self.LIMITS.items()
                       if path == prefix or path.startswith(prefix)), None)
        if policy is None:
            return await call_next(request)

        limit, window = policy
        # Vercel supplies the client address in the forwarded chain; use its
        # right-most value (the edge-appended client) rather than trusting an
        # arbitrary left-most value supplied by the caller.
        forwarded = request.headers.get("x-forwarded-for", "")
        client_ip = forwarded.split(",")[-1].strip() if forwarded else (
            request.client.host if request.client else "unknown"
        )
        key = (client_ip, path)
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] >= window:
            hits.popleft()
        if len(hits) >= limit:
            return JSONResponse(
                {"detail": "Rate limit exceeded. Retry shortly."},
                status_code=429,
                headers={"Retry-After": str(max(1, int(window - (now - hits[0]))))},
            )
        hits.append(now)

        # Bound memory in long-lived workers.
        if len(self._hits) > 5000:
            for stale_key, stale_hits in list(self._hits.items()):
                if not stale_hits or now - stale_hits[-1] >= window:
                    self._hits.pop(stale_key, None)
                    if len(self._hits) <= 4000:
                        break
            if len(self._hits) > 5000:
                for stale_key in list(self._hits)[:len(self._hits) - 4000]:
                    self._hits.pop(stale_key, None)
        return await call_next(request)
