"""Analytics service computed from persisted PostgreSQL records."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.analytics_repository import AnalyticsRepository
from app.schemas.analytics import (
    AgentAnalyticsItem,
    AgentAnalyticsResponse,
    AnalyticsOverviewResponse,
    StatusBreakdownItem,
    TaskAnalyticsResponse,
)


class AnalyticsService:
    """Computes real persisted counts and workload metrics per user."""

    def __init__(self, session: AsyncSession) -> None:
        self.analytics = AnalyticsRepository(session)

    async def get_overview(self, user: User) -> AnalyticsOverviewResponse:
        counts = await self.analytics.get_overview_counts(user.id)
        return AnalyticsOverviewResponse(**counts)

    async def get_task_analytics(self, user: User) -> TaskAnalyticsResponse:
        status_rows, priority_rows = await self.analytics.get_task_breakdowns(
            user.id
        )
        total = sum(count for _, count in status_rows)
        return TaskAnalyticsResponse(
            total_tasks=total,
            by_status=[
                StatusBreakdownItem(key=key, count=count)
                for key, count in status_rows
            ],
            by_priority=[
                StatusBreakdownItem(key=key, count=count)
                for key, count in priority_rows
            ],
        )

    async def get_agent_analytics(self, user: User) -> AgentAnalyticsResponse:
        workloads = await self.analytics.get_agent_workloads(user.id)
        return AgentAnalyticsResponse(
            total_agents=len(workloads),
            agents=[
                AgentAnalyticsItem(
                    agent_id=agent.id,
                    codename=agent.codename,
                    name=agent.name,
                    enabled=agent.enabled,
                    status=agent.status,
                    assigned_tasks=assigned_count,
                    executions_count=exec_count,
                )
                for agent, assigned_count, exec_count in workloads
            ],
        )
