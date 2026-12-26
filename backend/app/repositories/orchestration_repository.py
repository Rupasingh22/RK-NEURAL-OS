"""Repository for Phase 4 AgentMessage and ApprovalCheckpoint records."""

from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.orchestration import AgentMessage, ApprovalCheckpoint


class OrchestrationRepository:
    """User-isolated data access for agent messages and approval checkpoints."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_messages_for_execution(
        self,
        user_id: UUID,
        execution_id: UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[AgentMessage], int]:
        filters = [
            AgentMessage.user_id == user_id,
            AgentMessage.execution_id == execution_id,
        ]
        count_stmt = select(func.count(AgentMessage.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(AgentMessage)
            .where(*filters)
            .order_by(AgentMessage.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def list_checkpoints_for_user(
        self,
        user_id: UUID,
        execution_id: UUID | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ApprovalCheckpoint], int]:
        filters = [ApprovalCheckpoint.user_id == user_id]
        if execution_id is not None:
            filters.append(ApprovalCheckpoint.execution_id == execution_id)
        if status:
            filters.append(ApprovalCheckpoint.status == status)

        count_stmt = select(func.count(ApprovalCheckpoint.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(ApprovalCheckpoint)
            .where(*filters)
            .order_by(desc(ApprovalCheckpoint.created_at))
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_checkpoint_for_user(
        self,
        user_id: UUID,
        execution_id: UUID,
        checkpoint_id: UUID,
    ) -> ApprovalCheckpoint | None:
        stmt = select(ApprovalCheckpoint).where(
            ApprovalCheckpoint.id == checkpoint_id,
            ApprovalCheckpoint.execution_id == execution_id,
            ApprovalCheckpoint.user_id == user_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()
