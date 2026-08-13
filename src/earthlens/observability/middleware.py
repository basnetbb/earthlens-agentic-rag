"""HTTP request logging that excludes bodies and query strings."""

import time
from uuid import UUID, uuid4

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from earthlens.observability.logging import request_id_context

logger = structlog.get_logger(__name__)


def _request_id(value: str | None) -> str:
    if value is None:
        return str(uuid4())
    try:
        return str(UUID(value))
    except ValueError:
        return str(uuid4())


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Add a request ID and emit one structured completion event."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = _request_id(request.headers.get("X-Request-ID"))
        token = request_id_context.set(request_id)
        started = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            error_category = None
            if status_code >= 500:
                error_category = "server_error"
            elif status_code >= 400:
                error_category = "client_error"
            await logger.ainfo(
                "http_request_completed",
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                duration_ms=duration_ms,
                error_category=error_category,
            )
            request_id_context.reset(token)
