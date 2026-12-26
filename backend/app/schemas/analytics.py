"""Analytics response schemas."""

from uuid import UUID

from pydantic import BaseModel


class AnalyticsOverviewResponse(BaseModel):
    """High-level platform counts computed from persisted user data."""

    total_agents: int
    enabled_agents: int
    total_tasks: int
    active_tasks: int
    completed_tasks: int
    failed_tasks: int
    total_documents: int
    total_memories: int
    total_executions: int


class StatusBreakdownItem(BaseModel):
    """Count grouped by status or priority."""

    key: str
    count: int


class TaskAnalyticsResponse(BaseModel):
    """Persisted task distribution analytics."""

    total_tasks: int
    by_status: list[StatusBreakdownItem]
    by_priority: list[StatusBreakdownItem]


class AgentAnalyticsItem(BaseModel):
    """Per-agent persisted workload statistics."""

    agent_id: UUID
    codename: str
    name: str
    enabled: bool
    status: str
    assigned_tasks: int
    executions_count: int


class AgentAnalyticsResponse(BaseModel):
    """Persisted agent performance & allocation breakdown."""

    total_agents: int
    agents: list[AgentAnalyticsItem]
