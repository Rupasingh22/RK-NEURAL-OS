"""Agent profile, configuration, and status endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.agent import (
    AgentConfigurationUpdate,
    AgentResponse,
    AgentStatusUpdate,
)
from app.schemas.common import PaginatedResponse
from app.services.agent_service import AgentService

router = APIRouter(prefix="/agents", tags=["Agents"])


@router.get(
    "",
    response_model=PaginatedResponse[AgentResponse],
    summary="List user-scoped agents",
)
async def list_agents(
    enabled: bool | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AgentResponse]:
    return await AgentService(db).list_agents(
        user=current_user,
        enabled=enabled,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{agent_id}",
    response_model=AgentResponse,
    summary="Get agent details and configuration",
)
async def get_agent(
    agent_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    return await AgentService(db).get_agent(current_user, agent_id)


@router.patch(
    "/{agent_id}/configuration",
    response_model=AgentResponse,
    summary="Update agent configuration parameters",
)
async def update_agent_configuration(
    agent_id: UUID,
    payload: AgentConfigurationUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    return await AgentService(db).update_configuration(
        current_user, agent_id, payload
    )


@router.patch(
    "/{agent_id}/status",
    response_model=AgentResponse,
    summary="Enable, disable, or update agent status",
)
async def update_agent_status(
    agent_id: UUID,
    payload: AgentStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentResponse:
    return await AgentService(db).update_status(current_user, agent_id, payload)
