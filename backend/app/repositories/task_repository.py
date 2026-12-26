"""Task repository with filtering, sorting, and pagination."""

from uuid import UUID

from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task


class TaskRepository:
    """Data access methods for user-scoped Tasks."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        user_id: UUID,
        title: str,
        description: str,
        priority: str,
        status: str,
        assigned_agent_id: UUID | None,
    ) -> Task:
        task = Task(
            user_id=user_id,
            title=title,
            description=description,
            priority=priority,
            status=status,
            assigned_agent_id=assigned_agent_id,
            stage_summary="Persisted in PostgreSQL · AI execution pending Phase 4",
            progress=0,
        )
        self.session.add(task)
        await self.session.flush()
        return task

    async def list_for_user(
        self,
        user_id: UUID,
        status: str | None = None,
        priority: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Task], int]:
        filters = [Task.user_id == user_id]
        if status:
            filters.append(Task.status == status)
        if priority:
            filters.append(Task.priority == priority)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                Task.title.ilike(pattern) | Task.description.ilike(pattern)
            )

        count_stmt = select(func.count(Task.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        sort_column = {
            "created_at": Task.created_at,
            "updated_at": Task.updated_at,
            "priority": Task.priority,
            "status": Task.status,
            "title": Task.title,
        }.get(sort_by, Task.created_at)
        order_fn = asc if sort_order == "asc" else desc

        stmt = (
            select(Task)
            .where(*filters)
            .order_by(order_fn(sort_column))
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_for_user(self, user_id: UUID, task_id: UUID) -> Task | None:
        stmt = select(Task).where(Task.id == task_id, Task.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def delete(self, task: Task) -> None:
        await self.session.delete(task)
        await self.session.flush()
