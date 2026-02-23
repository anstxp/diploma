"""
Hemax · Chem API — Application factory

Usage (standalone):
    uvicorn chem.chem_api.app:app --reload

Usage (mounted into Hemax main app):
    from chem.chem_api.app import create_app
    chem_app = create_app()
    main_app.mount("/api/v1", chem_app)

    # Or include just the router:
    from chem.chem_api.router import router as chem_router
    main_app.include_router(chem_router, prefix="/api/v1")
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .exceptions import register_exception_handlers
from .middleware import RequestIDMiddleware, TimingMiddleware
from .router import router, public_router

logger = logging.getLogger("chem.chem_api")

logging.basicConfig(
    level=os.getenv("HEMAX_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)

def create_app(
    *,
    title: str = "Hemax · Clinical Chemistry API",
    description: str = (
        "Biochemistry interpretation module for the **Hemax** health platform.\n\n"
        "Accepts raw lab panels and returns structured clinical signals, "
        "derived values, pattern-based alerts, and next-step recommendations.\n\n"
        "All interpretations are **educational** — not a substitute for clinical judgement."
    ),
    version: str = "1.0.0",
    root_path: str = "",
    cors_origins: list[str] | None = None,
    docs_url: str | None = "/docs",
    redoc_url: str | None = "/redoc",
) -> FastAPI:
    """
    Create and configure the Chem API FastAPI application.

    Parameters
    ----------
    cors_origins:
        Allowed CORS origins. Defaults to the HEMAX_CORS_ORIGINS env var
        (comma-separated), or ["*"] if unset.
    root_path:
        ASGI root_path for reverse-proxy deployments (e.g. "/api/v1/chem").
    """
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # startup
        logger.info("Hemax Chem API starting up (version=%s)", version)
        yield
        # shutdown
        logger.info("Hemax Chem API shutting down")

    app = FastAPI(
        title=title,
        description=description,
        version=version,
        root_path=root_path,
        docs_url=docs_url,
        redoc_url=redoc_url,
        lifespan=lifespan,
        openapi_tags=[
            {
                "name": "Clinical Chemistry",
                "description": "Biochemistry panel analysis, lab catalogue, and module health.",
            }
        ],
    )

    # CORS
    origins = cors_origins
    if origins is None:
        env_origins = os.getenv("HEMAX_CORS_ORIGINS", "*")
        origins = [o.strip() for o in env_origins.split(",") if o.strip()] or ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Process-Time-Ms"],
    )

    # Custom middleware (order matters: outermost first)
    app.add_middleware(TimingMiddleware)
    app.add_middleware(RequestIDMiddleware)

    # Exception handlers
    register_exception_handlers(app)

    # Router
    app.include_router(router)
    app.include_router(public_router)

    return app

app = create_app()
