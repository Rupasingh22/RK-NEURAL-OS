"""Agent and configuration service."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.agent import AgentConfiguration
from app.models.user import User
from app.repositories.agent_repository import AgentRepository
from app.schemas.agent import (
    AgentConfigurationUpdate,
    AgentResponse,
    AgentStatusUpdate,
)
from app.schemas.common import PaginatedResponse


class AgentService:
    """Manages user-scoped autonomous agent profiles and configurations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.agents = AgentRepository(session)

    async def list_agents(
        self,
        user: User,
        enabled: bool | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[AgentResponse]:
        # Idempotently provision any newly added Phase 5 specialist agents for existing users
        added = await self.agents.ensure_defaults_for_user(user.id)
        if added:
            await self.session.commit()
        items, total = await self.agents.list_for_user(
            user_id=user.id,
            enabled=enabled,
            search=search,
            limit=limit,
            offset=offset,
        )
        return PaginatedResponse(
            items=[AgentResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_agent(self, user: User, agent_id: UUID) -> AgentResponse:
        agent = await self.agents.get_for_user(user.id, agent_id)
        if agent is None:
            raise NotFoundError("Agent not found")
        return AgentResponse.model_validate(agent)

    async def update_configuration(
        self,
        user: User,
        agent_id: UUID,
        payload: AgentConfigurationUpdate,
    ) -> AgentResponse:
        agent = await self.agents.get_for_user(user.id, agent_id)
        if agent is None:
            raise NotFoundError("Agent not found")

        config = agent.configuration
        if config is None:
            config = AgentConfiguration(
                agent_id=agent.id,
                user_id=user.id,
                model_slot="Unconfigured",
            )
            self.session.add(config)
            agent.configuration = config

        updates = payload.model_dump(exclude_unset=True)
        for field, value in updates.items():
            if field == "tool_access" and value is not None:
                config.tool_access = dict(value)
            elif value is not None:
                setattr(config, field, value)

        await self.session.commit()
        refreshed = await self.agents.get_for_user(user.id, agent_id)
        return AgentResponse.model_validate(refreshed or agent)

    async def update_status(
        self,
        user: User,
        agent_id: UUID,
        payload: AgentStatusUpdate,
    ) -> AgentResponse:
        agent = await self.agents.get_for_user(user.id, agent_id)
        if agent is None:
            raise NotFoundError("Agent not found")

        agent.enabled = payload.enabled
        if payload.status is not None:
            agent.status = payload.status
        else:
            agent.status = "standby" if payload.enabled else "idle"

        await self.session.commit()
        refreshed = await self.agents.get_for_user(user.id, agent_id)
        return AgentResponse.model_validate(refreshed or agent)
