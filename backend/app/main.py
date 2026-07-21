"""
Application entry point.

Order of operations:
  1. Configure logging.
  2. Create FastAPI app with metadata.
  3. Register middleware (CORS, request-ID).
  4. Register global exception handlers.
  5. Mount API routers.
  6. Serve static frontend files (if present).
"""

import uuid
import time
from pathlib import Path

import structlog
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.exceptions import QuizRAGError
from app.core.logging import logger, setup_logging
from app.models.schemas import ErrorResponse
from app.api import health, ingest, lessons, quiz

setup_logging()


# ── App factory ───────────────────────────────────────────────────────────────

def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Production-ready RAG-based quiz generation API. "
            "Ingest lesson transcripts, then generate quizzes using Gemini + ChromaDB."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # ── CORS ──────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Request ID + logging middleware ───────────────────────────────────
    @app.middleware("http")
    async def request_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        t0 = time.perf_counter()

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        logger.info(
            "request_start",
            method=request.method,
            path=request.url.path,
        )
        response = await call_next(request)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        logger.info(
            "request_end",
            status_code=response.status_code,
            elapsed_ms=elapsed_ms,
        )
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
        return response

    # ── Global exception handlers ─────────────────────────────────────────

    @app.exception_handler(QuizRAGError)
    async def quiz_rag_error_handler(request: Request, exc: QuizRAGError) -> JSONResponse:
        logger.warning(
            "handled_error",
            error_code=exc.error_code,
            message=exc.message,
            path=request.url.path,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error=exc.message,
                errorCode=exc.error_code,
                detail=exc.detail,
                requestId=request.headers.get("X-Request-ID"),
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_exception", path=request.url.path, error=str(exc))
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                error="An unexpected error occurred.",
                errorCode="INTERNAL_ERROR",
                detail=str(exc) if settings.ENVIRONMENT != "production" else None,
                requestId=request.headers.get("X-Request-ID"),
            ).model_dump(),
        )

    # ── Routers ───────────────────────────────────────────────────────────
    prefix = "/api/v1"
    app.include_router(health.router, prefix=prefix, tags=["health"])
    app.include_router(ingest.router, prefix=prefix, tags=["ingestion"])
    app.include_router(quiz.router, prefix=prefix, tags=["quiz"])
    app.include_router(lessons.router, prefix=prefix, tags=["lessons"])

    # ── Static frontend ───────────────────────────────────────────────────
    static_dir = Path(__file__).parent.parent / "static"
    if static_dir.exists():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
        logger.info("serving_static_frontend", path=str(static_dir))
    else:
        @app.get("/", include_in_schema=False)
        async def root():
            return {
                "message": f"{settings.APP_NAME} API",
                "version": settings.APP_VERSION,
                "docs": "/docs",
            }

    return app


app = create_app()
