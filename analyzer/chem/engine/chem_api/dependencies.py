"""
Hemax · Chem API — Dependencies

Provides reusable FastAPI `Depends(...)` callables:

  - get_api_key  : validates the X-API-Key header (if AUTH_ENABLED=true in env).
                   When disabled (default for development), passes through silently.
  - get_request_id : surfaces request.state.request_id set by RequestIDMiddleware.

Plug these into your router with:

    @router.post("/analyze", dependencies=[Depends(get_api_key)])
    async def analyze(...):
        ...
"""
from __future__ import annotations

import os
import logging

from fastapi import Depends, Header, HTTPException, Request, status

logger = logging.getLogger("chem.chem_api")

_AUTH_ENABLED = os.getenv("HEMAX_CHEM_AUTH_ENABLED", "false").lower() in ("1", "true", "yes")
_API_KEYS: set[str] = {
    k.strip()
    for k in os.getenv("HEMAX_CHEM_API_KEYS", "").split(",")
    if k.strip()
}

async def get_api_key(x_api_key: str | None = Header(default=None)) -> str | None:
    """
    Validate X-API-Key header.

    - If HEMAX_CHEM_AUTH_ENABLED is falsy (default), this is a no-op.
    - If enabled, the key must appear in the comma-separated HEMAX_CHEM_API_KEYS env var.

    Integrate with your Hemax auth service by replacing this with a call to
    your central auth module (e.g. `from chem.auth import verify_token`).
    """
    if not _AUTH_ENABLED:
        return None
    if not x_api_key or x_api_key not in _API_KEYS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Valid X-API-Key header is required."},
        )
    return x_api_key

async def get_request_id(request: Request) -> str | None:
    """Return the request ID set by RequestIDMiddleware."""
    return getattr(request.state, "request_id", None)
