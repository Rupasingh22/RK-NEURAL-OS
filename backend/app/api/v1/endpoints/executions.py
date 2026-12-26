"""Execution history, logs, real-time SSE streaming, messages, and checkpoint endpoints."""

import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.engine.events import event_bus
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.execution import ExecutionLogResponse, TaskExecutionResponse
from app.schemas.orchestration import (
    AgentMessageResponse,
    ApprovalCheckpointResponse,
    CheckpointDecisionRequest,
)
from app.services.execution_service import ExecutionService
from app.services.orchestration_service import OrchestrationService

router = APIRouter(prefix="/executions", tags=["Executions"])
checkpoints_router = APIRouter(prefix="/checkpoints", tags=["Approval Checkpoints"])


@router.get(
    "",
    response_model=PaginatedResponse[TaskExecutionResponse],
    summary="List task execution history records",
)
async def list_executions(
    task_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TaskExecutionResponse]:
    return await ExecutionService(db).list_executions(
        user=current_user,
        task_id=task_id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{execution_id}",
    response_model=TaskExecutionResponse,
    summary="Get execution record by ID",
)
async def get_execution(
    execution_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskExecutionResponse:
    return await ExecutionService(db).get_execution(current_user, execution_id)


@router.get(
    "/{execution_id}/logs",
    response_model=PaginatedResponse[ExecutionLogResponse],
    summary="Get structured logs for an execution record",
)
async def list_execution_logs(
    execution_id: UUID,
    level: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ExecutionLogResponse]:
    return await ExecutionService(db).list_execution_logs(
        user=current_user,
        execution_id=execution_id,
        level=level,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{execution_id}/messages",
    response_model=PaginatedResponse[AgentMessageResponse],
    summary="Get agent-to-agent delegation, handoff, and critique messages",
)
async def list_execution_messages(
    execution_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AgentMessageResponse]:
    return await OrchestrationService(db).list_messages(
        user=current_user,
        execution_id=execution_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{execution_id}/checkpoints",
    response_model=PaginatedResponse[ApprovalCheckpointResponse],
    summary="List human-in-the-loop approval checkpoints for an execution",
)
async def list_execution_checkpoints(
    execution_id: UUID,
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ApprovalCheckpointResponse]:
    return await OrchestrationService(db).list_checkpoints(
        user=current_user,
        execution_id=execution_id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{execution_id}/checkpoints/{checkpoint_id}/decide",
    response_model=ApprovalCheckpointResponse,
    summary="Approve or reject a pending human-in-the-loop checkpoint",
)
async def decide_checkpoint(
    execution_id: UUID,
    checkpoint_id: UUID,
    payload: CheckpointDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApprovalCheckpointResponse:
    return await OrchestrationService(db).decide_checkpoint(
        user=current_user,
        execution_id=execution_id,
        checkpoint_id=checkpoint_id,
        payload=payload,
    )


@router.post(
    "/{execution_id}/cancel",
    response_model=TaskExecutionResponse,
    summary="Request cooperative cancellation of an active execution",
)
async def cancel_execution(
    execution_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskExecutionResponse:
    return await OrchestrationService(db).cancel_execution(current_user, execution_id)


@router.post(
    "/{execution_id}/retry",
    response_model=TaskExecutionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry a failed or cancelled execution as a new run",
)
async def retry_execution(
    execution_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskExecutionResponse:
    return await OrchestrationService(db).retry_execution(current_user, execution_id)


@router.get(
    "/{execution_id}/stream",
    summary="Stream real-time execution events via Server-Sent Events",
)
async def stream_execution_events(
    execution_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    execution = await ExecutionService(db).get_execution(current_user, execution_id)
    if execution is None:
        raise NotFoundError("Execution record not found")

    async def event_generator():
        queue = event_bus.subscribe(execution_id)
        try:
            init_data = json.dumps(
                {
                    "execution_id": str(execution.id),
                    "status": execution.status,
                    "stage_name": execution.stage_name,
                    "current_node": execution.current_node,
                    "hop_count": execution.hop_count,
                    "total_tokens": execution.total_tokens,
                }
            )
            yield f"event: status\ndata: {init_data}\n\n"

            if execution.status in {"completed", "failed", "cancelled"}:
                return

            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    ev_name = msg.get("event", "message")
                    ev_data = json.dumps(msg.get("data", {}))
                    yield f"event: {ev_name}\ndata: {ev_data}\n\n"
                    if ev_name in {"completed", "failed", "cancelled"}:
                        break
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            event_bus.unsubscribe(execution_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@checkpoints_router.get(
    "",
    response_model=PaginatedResponse[ApprovalCheckpointResponse],
    summary="List all approval checkpoints for the authenticated operator",
)
async def list_all_checkpoints(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ApprovalCheckpointResponse]:
    return await OrchestrationService(db).list_checkpoints(
        user=current_user,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
