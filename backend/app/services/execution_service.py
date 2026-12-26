"""Execution history and log retrieval service."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.user import User
from app.repositories.execution_repository import ExecutionRepository
from app.schemas.common import PaginatedResponse
from app.schemas.execution import ExecutionLogResponse, TaskExecutionResponse


class ExecutionService:
    """Provides user-scoped read access to task executions and logs."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.executions = ExecutionRepository(session)

    async def list_executions(
        self,
        user: User,
        task_id: UUID | None = None,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResponse[TaskExecutionResponse]:
        items, total = await self.executions.list_for_user(
            user_id=user.id,
            task_id=task_id,
            status=status,
            limit=limit,
            offset=offset,
        )
        return PaginatedResponse(
            items=[TaskExecutionResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_execution(
        self, user: User, execution_id: UUID
    ) -> TaskExecutionResponse:
        execution = await self.executions.get_for_user(user.id, execution_id)
        if execution is None:
            raise NotFoundError("Execution record not found")
        return TaskExecutionResponse.model_validate(execution)

    async def list_execution_logs(
        self,
        user: User,
        execution_id: UUID,
        level: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> PaginatedResponse[ExecutionLogResponse]:
        execution = await self.executions.get_for_user(user.id, execution_id)
        if execution is None:
            raise NotFoundError("Execution record not found")

        items, total = await self.executions.list_logs_for_execution(
            user_id=user.id,
            execution_id=execution_id,
            level=level,
            limit=limit,
            offset=offset,
        )
        return PaginatedResponse(
            items=[ExecutionLogResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )
