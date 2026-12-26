"""Health check endpoints for RK-NEURAL OS."""

from datetime import datetime, timezone

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.db.session import check_db_connection
from app.schemas.health import HealthResponse

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    summary="Service health check",
    description="Returns current operational status, PostgreSQL connectivity, and metadata for RK-NEURAL OS.",
)
async def get_health() -> HealthResponse:
    """Return service liveness, database connectivity, and metadata."""
    settings = get_settings()
    db_ok = await check_db_connection()
    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        database="connected" if db_ok else "unavailable",
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/ready",
    summary="Readiness probe (PostgreSQL connectivity)",
    description="Returns 200 when PostgreSQL is reachable and 503 otherwise.",
)
async def get_readiness(response: Response) -> dict[str, str]:
    db_ok = await check_db_connection()
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "database": "unavailable"}
    return {"status": "ready", "database": "connected"}


@router.get(
    "/live",
    summary="Liveness probe",
    description="Returns 200 when the FastAPI process event loop is responsive.",
)
async def get_liveness() -> dict[str, str]:
    return {"status": "alive"}
