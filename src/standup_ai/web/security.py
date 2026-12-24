"""Local-only security middleware protecting the 127.0.0.1 standup server.

Defends against same-browser attacks (CSRF, DNS rebinding, cross-origin reads):
- Validates Host header against the bound loopback port.
- Validates Origin (and Referer on mutating requests when Origin is absent).
- Rejects cross-origin preflight OPTIONS and emits no permissive CORS headers.
- Requires a cryptographically random per-launch X-Standup-Token on all /api/* routes.
"""

from __future__ import annotations

import hmac
import secrets
from urllib.parse import urlparse

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

TOKEN_HEADER = "X-Standup-Token"
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def generate_launch_token() -> str:
    """Generate a fresh, cryptographically random per-launch access token."""
    return secrets.token_urlsafe(32)


class LocalSecurityMiddleware(BaseHTTPMiddleware):
    """Enforce Host, Origin/Referer, no-CORS, and per-launch token checks."""

    def __init__(self, app, *, port: int, launch_token: str) -> None:
        super().__init__(app)
        if not launch_token or len(launch_token) < 16:
            raise ValueError("launch_token must be a non-empty random token")
        self._port = int(port)
        self._launch_token = launch_token
        self._allowed_hosts = frozenset(
            {
                f"127.0.0.1:{self._port}",
                f"localhost:{self._port}",
            }
        )
        self._allowed_origins = frozenset(
            {
                f"http://127.0.0.1:{self._port}",
                f"http://localhost:{self._port}",
            }
        )

    def _is_allowed_host(self, host: str | None) -> bool:
        if not host:
            return False
        normalized = host.strip().lower()
        if normalized in self._allowed_hosts:
            return True
        if self._port == 80 and normalized in {"127.0.0.1", "localhost"}:
            return True
        return False

    def _is_allowed_origin(self, origin: str) -> bool:
        return origin.strip().lower() in self._allowed_origins

    def _is_allowed_referer(self, referer: str) -> bool:
        parsed = urlparse(referer.strip())
        if parsed.scheme.lower() != "http" or not parsed.netloc:
            return False
        origin = f"http://{parsed.netloc.lower()}"
        return origin in self._allowed_origins

    async def dispatch(self, request: Request, call_next) -> Response:
        # 1. Host header validation (DNS rebinding protection)
        host = request.headers.get("host")
        if not self._is_allowed_host(host):
            return self._reject(403, "Forbidden: invalid Host header")

        # 2. Origin header validation (cross-origin & CSRF protection)
        origin = request.headers.get("origin")
        if origin is not None:
            if not self._is_allowed_origin(origin):
                return self._reject(403, "Forbidden: cross-origin request rejected")

        # 3. Reject OPTIONS preflight requests outright (no CORS allowed)
        if request.method.upper() == "OPTIONS":
            return self._reject(403, "Forbidden: cross-origin preflight not permitted")

        # 4. Referer validation on mutating requests when Origin is absent
        if origin is None and request.method.upper() in _MUTATING_METHODS:
            referer = request.headers.get("referer")
            if referer is not None and not self._is_allowed_referer(referer):
                return self._reject(403, "Forbidden: invalid Referer header")

        # 5. Per-launch random token required on all /api/* routes
        if request.url.path.startswith("/api/"):
            provided = request.headers.get(TOKEN_HEADER, "")
            if not provided or not hmac.compare_digest(provided, self._launch_token):
                return self._reject(401, "Unauthorized: invalid or missing launch token")

        response = await call_next(request)
        return self._harden_headers(request, response)

    @staticmethod
    def _reject(status_code: int, detail: str) -> JSONResponse:
        response = JSONResponse({"detail": detail}, status_code=status_code)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @staticmethod
    def _harden_headers(request: Request, response: Response) -> Response:
        # Never expose permissive CORS headers
        for header in (
            "access-control-allow-origin",
            "access-control-allow-credentials",
            "access-control-allow-methods",
            "access-control-allow-headers",
        ):
            if header in response.headers:
                del response.headers[header]
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response
