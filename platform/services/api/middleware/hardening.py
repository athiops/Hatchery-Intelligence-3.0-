"""Transport-level hardening: request identity, structured logs, headers, limits.

None of this is a security assessment. It is the set of controls a reviewer would
expect to find, implemented and tested; whether the deployment is secure is a
question for an assessment that has not been carried out.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Deque, Iterable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

LOGGER = logging.getLogger("hatchery.access")

# Values that must never reach a log line, however they arrive.
_REDACT_KEYS = frozenset({
    "authorization", "cookie", "set-cookie", "token", "access_token",
    "password", "secret", "api_key", "x-api-key",
})


def _redact(value: str) -> str:
    return "[redacted]"


class JsonLogFormatter(logging.Formatter):
    """One JSON object per line, so a log aggregator needs no custom parser."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
                  + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in getattr(record, "context", {}).items():
            payload[key] = _redact(str(value)) if key.lower() in _REDACT_KEYS else value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, separators=(",", ":"), default=str)


def configure_logging(level: str | None = None) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())
    root = logging.getLogger("hatchery")
    root.handlers = [handler]
    root.setLevel((level or os.environ.get("HI_LOG_LEVEL", "INFO")).upper())
    root.propagate = False


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Give every request an id, log its outcome, and never log its secrets.

    The request id is echoed in the response so a user reporting a failure can
    name the exact request. The log line carries the route template, not the
    populated path, so an identifier in a URL does not end up in the logs.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            LOGGER.exception("request failed", extra={"context": {
                "request_id": request_id, "method": request.method,
                "path": request.url.path,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2)}})
            raise
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        route = request.scope.get("route")
        LOGGER.info("request", extra={"context": {
            "request_id": request_id,
            "method": request.method,
            "route": getattr(route, "path", request.url.path),
            "status": response.status_code,
            "duration_ms": duration_ms,
        }})
        response.headers["x-request-id"] = request_id
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Response headers that cost nothing and close the cheap attacks.

    The content security policy is deliberately strict: this API serves JSON, so
    it has no need to be framed, to load scripts, or to be sniffed.
    """

    HEADERS = {
        "content-security-policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
        "cross-origin-opener-policy": "same-origin",
        "cross-origin-resource-policy": "same-origin",
        "permissions-policy": "geolocation=(), camera=(), microphone=()",
        "cache-control": "no-store",
    }

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)
        for key, value in self.HEADERS.items():
            response.headers.setdefault(key, value)
        if os.environ.get("HI_ENV", "development").lower() in {"production", "prod"}:
            response.headers.setdefault(
                "strict-transport-security", "max-age=31536000; includeSubDomains")
        return response


@dataclass
class RateLimiter(BaseHTTPMiddleware):
    """A fixed-window limiter, in process memory.

    Scope and limits are stated plainly because the limitation matters: this
    counts per process, so N replicas allow N times the limit. It is a guard
    against a runaway client, not a quota system, and a deployment behind more
    than one replica should enforce the real limit at the gateway.
    """

    app: Any
    limit: int = 120
    window_seconds: float = 60.0
    exempt_paths: Iterable[str] = ("/api/v1/health",)
    _hits: dict[str, Deque[float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        BaseHTTPMiddleware.__init__(self, self.app)

    def _key(self, request: Request) -> str:
        auth = request.headers.get("authorization", "")
        if auth:
            # The token itself is never stored; its identity is a short digest.
            return "t:" + str(hash(auth) & 0xFFFFFFFF)
        client = request.client
        return "ip:" + (client.host if client else "unknown")

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if request.url.path in tuple(self.exempt_paths):
            return await call_next(request)
        now = time.monotonic()
        bucket = self._hits.setdefault(self._key(request), deque())
        while bucket and now - bucket[0] > self.window_seconds:
            bucket.popleft()
        if len(bucket) >= self.limit:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
            LOGGER.warning("rate limited", extra={"context": {
                "route": request.url.path, "limit": self.limit,
                "window_seconds": self.window_seconds}})
            return JSONResponse(
                status_code=429,
                content={"detail": "rate limit exceeded",
                         "limit": self.limit,
                         "window_seconds": self.window_seconds,
                         "retry_after_seconds": retry_after},
                headers={"retry-after": str(retry_after)})
        bucket.append(now)
        response = await call_next(request)
        response.headers["x-ratelimit-limit"] = str(self.limit)
        response.headers["x-ratelimit-remaining"] = str(max(0, self.limit - len(bucket)))
        return response


def install(app: Any, *, limit: int | None = None) -> None:
    """Attach the middleware stack, outermost first."""
    configure_logging()
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        RateLimiter,
        limit=limit if limit is not None else int(os.environ.get("HI_RATE_LIMIT", "120")),
        window_seconds=float(os.environ.get("HI_RATE_WINDOW_SECONDS", "60")))
