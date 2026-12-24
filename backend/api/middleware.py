"""Security middleware: rate limiting, security headers, request size enforcement."""
import hmac
import time
import logging
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Set

from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds defensive HTTP headers to every response."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        h = response.headers
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["X-XSS-Protection"] = "1; mode=block"
        h["Referrer-Policy"] = "strict-origin-when-cross-origin"
        h["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        h["Cache-Control"] = "no-store"
        # Don't set HSTS here — that's the reverse proxy's job
        return response


class _BodyTooLarge(HTTPException):
    """Raised from receive() once a body passes the limit.

    It is an HTTPException so that FastAPI, which turns other errors met
    while reading a body into a 400, answers 413 when a route reads it.
    """

    def __init__(self, max_bytes: int):
        super().__init__(status_code=413, detail=f"Request body too large (max {max_bytes // 1024}KB)")


class RequestSizeLimitMiddleware:
    """Rejects bodies above a configurable limit before they reach route handlers.

    Content-Length lets most oversized requests be refused without reading
    them, but a chunked body has no Content-Length, so the bytes that arrive
    are counted as well and the request fails as soon as they pass the limit.

    path_limits maps a path prefix to its own limit, for routes such as file
    uploads that enforce a larger cap themselves.
    """

    def __init__(self, app, max_bytes: int = 1 * 1024 * 1024,  # 1 MB default
                 path_limits: Optional[Dict[str, int]] = None):
        self.app = app
        self.max_bytes = max_bytes
        self.path_limits = dict(path_limits or {})

    def _limit_for(self, path: str) -> int:
        for prefix, limit in self.path_limits.items():
            if path.startswith(prefix):
                return limit
        return self.max_bytes

    @staticmethod
    def _too_large(max_bytes: int) -> JSONResponse:
        return JSONResponse(
            {"detail": f"Request body too large (max {max_bytes // 1024}KB)"},
            status_code=413,
        )

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        max_bytes = self._limit_for(scope["path"])
        content_length = Headers(scope=scope).get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > max_bytes:
            await self._too_large(max_bytes)(scope, receive, send)
            return

        received = 0
        exceeded = False
        response_started = False

        async def limited_receive():
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > max_bytes:
                    exceeded = True
                    raise _BodyTooLarge(max_bytes)
            return message

        async def guarded_send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                if exceeded:
                    # A handler caught the error and answered anyway (for
                    # example with its own parse error): answer 413 instead.
                    raise _BodyTooLarge(max_bytes)
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except _BodyTooLarge:
            if response_started:
                raise
            await self._too_large(max_bytes)(scope, receive, send)


class InMemoryRateLimiter:
    """
    Sliding-window rate limiter keyed by client IP.
    Thread-safe for asyncio (single-threaded event loop).

    X-Forwarded-For is believed only when the direct peer is a trusted proxy
    (settings.trusted_proxies, empty by default). Otherwise a client could put
    a new address in the header on every request and never be limited.
    """

    def __init__(self, max_calls: int, window_seconds: float, trusted_proxies: Optional[Iterable[str]] = None):
        self.max_calls = max_calls
        self.window = window_seconds
        self._trusted_proxies = None if trusted_proxies is None else set(trusted_proxies)
        self._buckets: Dict[str, List[float]] = defaultdict(list)

    @property
    def trusted_proxies(self) -> Set[str]:
        if self._trusted_proxies is not None:
            return self._trusted_proxies
        from backend.config.settings import settings
        return settings.trusted_proxies

    def _client_key(self, request: Request) -> str:
        peer = request.client.host if request.client else "unknown"
        trusted = self.trusted_proxies
        if peer not in trusted:
            return peer
        forwarded = request.headers.get("X-Forwarded-For", "")
        hops = [h.strip() for h in forwarded.split(",") if h.strip()]
        # Each proxy appends the address it received the request from, so the
        # client is the rightmost hop that is not one of our own proxies.
        for hop in reversed(hops):
            if hop not in trusted:
                return hop
        return peer

    def check(self, request: Request) -> None:
        key = self._client_key(request)
        now = time.monotonic()
        bucket = self._buckets[key]
        # Evict expired timestamps
        self._buckets[key] = [t for t in bucket if now - t < self.window]
        if len(self._buckets[key]) >= self.max_calls:
            retry_after = int(self.window - (now - self._buckets[key][0])) + 1
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please slow down.",
                headers={"Retry-After": str(retry_after)},
            )
        self._buckets[key].append(now)


# Shared limiter instances — imported and used as FastAPI dependencies
ai_limiter = InMemoryRateLimiter(max_calls=20, window_seconds=60)   # 20 AI calls/min per IP
api_limiter = InMemoryRateLimiter(max_calls=200, window_seconds=60)  # 200 CRUD calls/min per IP


class APIKeyAuthMiddleware(BaseHTTPMiddleware):
    """Require X-API-Key header on all non-exempt, non-OPTIONS requests.
    Accepts both the shared system key (from settings) and user-managed external keys (from DB).
    """

    EXEMPT_PATHS = {"/health", "/health/api-key", "/docs", "/openapi.json", "/redoc",
                    "/live-assist/widget.js", "/live-assist/events"}

    def __init__(self, app, api_key: str):
        super().__init__(app)
        self.api_key = api_key

    async def _check_external_key(self, key: str) -> bool:
        """Check whether key matches any enabled ExternalAPIKey row in the DB."""
        import hashlib
        from backend.models.engine import AsyncSessionLocal
        from backend.models.database import ExternalAPIKey
        from sqlalchemy import select as _select
        key_hash = hashlib.sha256(key.encode()).hexdigest()
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                _select(ExternalAPIKey).where(
                    ExternalAPIKey.key_hash == key_hash,
                    ExternalAPIKey.enabled == True,
                )
            )
            row = result.scalar_one_or_none()
            from backend.api.external_keys_api import is_expired
            if row and not is_expired(row.expires_at):
                row.last_used_at = __import__('backend.models.database', fromlist=['now_iso']).now_iso()
                await db.commit()
                return True
        return False

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS":
            return await call_next(request)
        if request.url.path in self.EXEMPT_PATHS:
            return await call_next(request)
        client_key = request.headers.get("X-API-Key", "")
        # Fast path: system key
        if hmac.compare_digest(client_key.encode(), self.api_key.encode()):
            return await call_next(request)
        # Slow path: check user-managed external keys
        try:
            if await self._check_external_key(client_key):
                return await call_next(request)
        except Exception:
            pass
        return JSONResponse({"detail": "Unauthorized"}, status_code=401)
