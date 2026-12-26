"""FastAPI application entry point for RK-NEURAL OS."""

from contextlib import asynccontextmanager
import logging
import time
from typing import AsyncIterator
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.core.metrics import metrics
from app.core.rate_limit import rate_limiter
from app.db.session import dispose_engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Handle startup and shutdown lifecycle events."""
    settings = get_settings()
    logger.info(
        "Starting %s v%s (%s)",
        settings.app_name,
        settings.app_version,
        settings.app_env,
    )
    yield
    await dispose_engine()
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    if settings.redis_url:
        rate_limiter._init_redis(settings.redis_url)
    configure_logging(
        level=settings.log_level,
        json_output=settings.app_env == "production",
    )

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Autonomous Multi-Agent Intelligence and Execution Platform",
        lifespan=lifespan,
    )

    register_exception_handlers(application)

    @application.middleware("http")
    async def security_and_metrics_middleware(
        request: Request, call_next
    ) -> Response:  # type: ignore[no-untyped-def]
        req_id = request.headers.get("X-Request-ID") or uuid4().hex[:12]
        token = request_id_ctx.set(req_id)
        started = time.perf_counter()
        path = request.url.path

        # Phase 9 sliding-window rate limiting on API endpoints (except health probes)
        rate_headers: dict[str, str] = {}
        if (
            settings.rate_limit_enabled
            and path.startswith(settings.api_v1_prefix)
            and not path.startswith(f"{settings.api_v1_prefix}/health")
        ):
            client_ip = request.client.host if request.client else "unknown"
            is_auth = path.startswith(f"{settings.api_v1_prefix}/auth")
            limit = (
                settings.rate_limit_auth_per_minute
                if is_auth
                else settings.rate_limit_api_per_minute
            )
            bucket_key = f"{'auth' if is_auth else 'api'}:{client_ip}"
            allowed, remaining, retry_after = rate_limiter.check(bucket_key, limit)
            rate_headers = {
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": str(remaining),
            }
            if not allowed:
                duration_ms = round((time.perf_counter() - started) * 1000, 2)
                metrics.record_request(429, duration_ms)
                metrics.record_security_event(
                    "rate_limit_exceeded",
                    "warn",
                    f"Rate limit exceeded for {bucket_key} ({limit}/min)",
                    path=path,
                )
                request_id_ctx.reset(token)
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Rate limit exceeded. Please retry shortly.",
                        "code": "rate_limit_exceeded",
                    },
                    headers={
                        "Retry-After": str(retry_after),
                        "X-Request-ID": req_id,
                        **rate_headers,
                    },
                )

        try:
            response: Response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            request_id_ctx.reset(token)

        metrics.record_request(response.status_code, duration_ms)
        if response.status_code in {401, 403}:
            metrics.record_security_event(
                "access_denied",
                "info" if response.status_code == 401 else "warn",
                f"HTTP {response.status_code} on {request.method} {path}",
                path=path,
            )

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        if settings.app_env == "production":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        for k, v in rate_headers.items():
            response.headers[k] = v

        logger.info(
            "method=%s path=%s status=%s duration_ms=%.2f",
            request.method,
            path,
            response.status_code,
            duration_ms,
        )
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-ID"],
    )

    application.include_router(api_router, prefix=settings.api_v1_prefix)

    @application.get("/", tags=["System"], summary="Platform root")
    async def root() -> dict[str, str]:
        """Return minimal platform identification."""
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "health": f"{settings.api_v1_prefix}/health",
        }

    return application


app = create_app()
