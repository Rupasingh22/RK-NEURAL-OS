"""Phase 9 authenticated system security & performance telemetry endpoint."""

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.metrics import metrics
from app.core.rate_limit import rate_limiter
from app.models.user import User

router = APIRouter(prefix="/system", tags=["System Metrics & Security"])


@router.get(
    "/metrics",
    summary="Get operational latency metrics, pool config, and recent security events",
)
async def get_system_metrics(
    _current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return non-sensitive operational and security telemetry (never exposes secrets)."""
    settings = get_settings()
    snap = metrics.snapshot()
    return {
        **snap,
        "security_controls": {
            "security_headers_enabled": True,
            "rate_limit_enabled": settings.rate_limit_enabled,
            "rate_limit_backend": rate_limiter.backend,
            "rate_limit_auth_per_minute": settings.rate_limit_auth_per_minute,
            "rate_limit_api_per_minute": settings.rate_limit_api_per_minute,
            "prompt_injection_screening": True,
            "jwt_algorithm": settings.jwt_algorithm,
            "cors_origins_count": len(settings.cors_origins),
        },
        "database_pool": {
            "pool_size": settings.db_pool_size,
            "max_overflow": settings.db_max_overflow,
            "pool_recycle_seconds": settings.db_pool_recycle,
            "pool_timeout_seconds": settings.db_pool_timeout,
        },
    }
