"""Task persistence service (no AI execution in Phase 3)."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.user import User
from app.repositories.agent_repository import AgentRepository
from app.repositories.execution_repository import ExecutionRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.common import PaginatedResponse
from app.schemas.task import TaskCreateRequest, TaskResponse, TaskUpdateRequest


class TaskService:
    """Handles user-scoped task persistence and lifecycle updates."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.tasks = TaskRepository(session)
        self.agents = AgentRepository(session)
        self.executions = ExecutionRepository(session)

    async def create_task(
        self, user: User, payload: TaskCreateRequest
    ) -> TaskResponse:
        if payload.assigned_agent_id is not None:
            agent = await self.agents.get_for_user(
                user.id, payload.assigned_agent_id
            )
            if agent is None:
                raise NotFoundError("Assigned agent not found for current user")

        task = await self.tasks.create(
            user_id=user.id,
            title=payload.title.strip(),
            description=payload.description.strip(),
            priority=payload.priority,
            status=payload.status,
            assigned_agent_id=payload.assigned_agent_id,
        )

        # Persist initial queued execution history record without executing AI
        execution = await self.executions.create_execution(
            task_id=task.id,
            user_id=user.id,
            agent_id=payload.assigned_agent_id,
            status="pending",
            stage_name="Task Persisted (Awaiting Phase 4 Execution Engine)",
        )
        await self.executions.add_log(
            execution_id=execution.id,
            user_id=user.id,
            level="INFO",
            component="api.tasks",
            message=f"Persisted task '{task.title}' ({task.priority} priority)",
            detail="Task record persisted to PostgreSQL; autonomous AI execution deferred to Phase 4.",
        )

        await self.session.commit()
        await self.session.refresh(task)
        return TaskResponse.model_validate(task)

    async def list_tasks(
        self,
        user: User,
        status: str | None = None,
        priority: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResponse[TaskResponse]:
        items, total = await self.tasks.list_for_user(
            user_id=user.id,
            status=status,
            priority=priority,
            search=search,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
        return PaginatedResponse(
            items=[TaskResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_task(self, user: User, task_id: UUID) -> TaskResponse:
        task = await self.tasks.get_for_user(user.id, task_id)
        if task is None:
            raise NotFoundError("Task not found")
        return TaskResponse.model_validate(task)

    async def update_task(
        self, user: User, task_id: UUID, payload: TaskUpdateRequest
    ) -> TaskResponse:
        task = await self.tasks.get_for_user(user.id, task_id)
        if task is None:
            raise NotFoundError("Task not found")

        updates = payload.model_dump(exclude_unset=True)
        if "assigned_agent_id" in updates and updates["assigned_agent_id"] is not None:
            agent = await self.agents.get_for_user(
                user.id, updates["assigned_agent_id"]
            )
            if agent is None:
                raise NotFoundError("Assigned agent not found for current user")

        for field, value in updates.items():
            if isinstance(value, str) and field in {"title", "description", "stage_summary"}:
                value = value.strip()
            setattr(task, field, value)

        await self.session.commit()
        await self.session.refresh(task)
        return TaskResponse.model_validate(task)

    async def delete_task(self, user: User, task_id: UUID) -> None:
        task = await self.tasks.get_for_user(user.id, task_id)
        if task is None:
            raise NotFoundError("Task not found")
        await self.tasks.delete(task)
        await self.session.commit()
