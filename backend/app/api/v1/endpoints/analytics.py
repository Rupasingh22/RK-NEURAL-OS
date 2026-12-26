"""Analytics endpoints backed by PostgreSQL aggregates."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.analytics import (
    AgentAnalyticsResponse,
    AnalyticsOverviewResponse,
    TaskAnalyticsResponse,
)
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Get platform overview counts",
)
async def get_overview_analytics(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsOverviewResponse:
    return await AnalyticsService(db).get_overview(current_user)


@router.get(
    "/tasks",
    response_model=TaskAnalyticsResponse,
    summary="Get task status and priority breakdown",
)
async def get_task_analytics(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskAnalyticsResponse:
    return await AnalyticsService(db).get_task_analytics(current_user)


@router.get(
    "/agents",
    response_model=AgentAnalyticsResponse,
    summary="Get agent workload and configuration summary",
)
async def get_agent_analytics(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentAnalyticsResponse:
    return await AnalyticsService(db).get_agent_analytics(current_user)
