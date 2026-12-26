"""TaskExecution and ExecutionLog repository."""

from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.execution import ExecutionLog, TaskExecution


class ExecutionRepository:
    """Data access methods for TaskExecution and ExecutionLog records."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_execution(
        self,
        task_id: UUID,
        user_id: UUID,
        agent_id: UUID | None,
        status: str,
        stage_name: str,
    ) -> TaskExecution:
        execution = TaskExecution(
            task_id=task_id,
            user_id=user_id,
            agent_id=agent_id,
            status=status,
            stage_name=stage_name,
        )
        self.session.add(execution)
        await self.session.flush()
        return execution

    async def add_log(
        self,
        execution_id: UUID,
        user_id: UUID,
        level: str,
        component: str,
        message: str,
        detail: str | None = None,
    ) -> ExecutionLog:
        log = ExecutionLog(
            execution_id=execution_id,
            user_id=user_id,
            level=level,
            component=component,
            message=message,
            detail=detail,
        )
        self.session.add(log)
        await self.session.flush()
        return log

    async def list_for_user(
        self,
        user_id: UUID,
        task_id: UUID | None = None,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[TaskExecution], int]:
        filters = [TaskExecution.user_id == user_id]
        if task_id:
            filters.append(TaskExecution.task_id == task_id)
        if status:
            filters.append(TaskExecution.status == status)

        count_stmt = select(func.count(TaskExecution.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(TaskExecution)
            .where(*filters)
            .order_by(desc(TaskExecution.created_at))
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_for_user(
        self, user_id: UUID, execution_id: UUID
    ) -> TaskExecution | None:
        stmt = select(TaskExecution).where(
            TaskExecution.id == execution_id, TaskExecution.user_id == user_id
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_logs_for_execution(
        self,
        user_id: UUID,
        execution_id: UUID,
        level: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[ExecutionLog], int]:
        filters = [
            ExecutionLog.execution_id == execution_id,
            ExecutionLog.user_id == user_id,
        ]
        if level:
            filters.append(ExecutionLog.level == level)

        count_stmt = select(func.count(ExecutionLog.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(ExecutionLog)
            .where(*filters)
            .order_by(ExecutionLog.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total
