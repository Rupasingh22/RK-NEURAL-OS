"""Task CRUD endpoints (persistence only; AI execution deferred to Phase 4)."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.execution import TaskExecutionResponse
from app.schemas.orchestration import ExecuteTaskRequest
from app.schemas.task import TaskCreateRequest, TaskResponse, TaskUpdateRequest
from app.services.orchestration_service import OrchestrationService
from app.services.task_service import TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Persist a new task record",
)
async def create_task(
    payload: TaskCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    return await TaskService(db).create_task(current_user, payload)


@router.get(
    "",
    response_model=PaginatedResponse[TaskResponse],
    summary="List tasks with filtering, sorting, and pagination",
)
async def list_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    sort_by: Literal["created_at", "updated_at", "priority", "status", "title"] = Query(
        default="created_at"
    ),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TaskResponse]:
    return await TaskService(db).list_tasks(
        user=current_user,
        status=status_filter,
        priority=priority,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Get a single task by ID",
)
async def get_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    return await TaskService(db).get_task(current_user, task_id)


@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Update task fields",
)
async def update_task(
    task_id: UUID,
    payload: TaskUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    return await TaskService(db).update_task(current_user, task_id, payload)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a task",
)
async def delete_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await TaskService(db).delete_task(current_user, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{task_id}/execute",
    response_model=TaskExecutionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Launch autonomous multi-agent LangGraph execution for a task",
)
async def execute_task(
    task_id: UUID,
    payload: ExecuteTaskRequest = Body(default_factory=ExecuteTaskRequest),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskExecutionResponse:
    return await OrchestrationService(db).start_execution(current_user, task_id, payload)
