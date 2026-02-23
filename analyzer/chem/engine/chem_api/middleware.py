"""
Hemax · Chem API — Middleware

  1. RequestIDMiddleware  — injects X-Request-ID into every request/response.
  2. TimingMiddleware     — adds X-Process-Time-Ms response header.

Both are lightweight ASGI middleware that work with any FastAPI app.
"""
from __future__ import annotations

import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Reads X-Request-ID from incoming request (if set by a gateway / client),
    or generates a new UUID4. Stores on request.state.request_id and echoes
    it back in the response header.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response: Response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

class TimingMiddleware(BaseHTTPMiddleware):
    """Adds X-Process-Time-Ms header showing server-side processing time."""

    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        response: Response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
        return response
