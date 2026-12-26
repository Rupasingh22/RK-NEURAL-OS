"""Phase 7 API endpoints for allowlisted tools and approval-bound execution steps."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.engine.tools import list_tools
from app.models.user import User
from app.schemas.tool_execution import (
    ExecutionStepCreateRequest,
    ExecutionStepDecisionRequest,
    ExecutionStepResponse,
    ToolDescriptorResponse,
)
from app.services.tool_execution_service import ToolExecutionService

tools_router = APIRouter(prefix="/tools", tags=["Controlled Execution Tools"])
steps_router = APIRouter(prefix="/executions", tags=["Execution Steps"])


@tools_router.get(
    "",
    response_model=list[ToolDescriptorResponse],
    summary="List registered allowlisted tools with risk classification",
)
async def get_registered_tools(
    _current_user: User = Depends(get_current_user),
) -> list[ToolDescriptorResponse]:
    return [
        ToolDescriptorResponse(
            name=t.name,
            description=t.description,
            risk_level=t.risk_level,  # type: ignore[arg-type]
            requires_approval=t.requires_approval,
            reversible=t.reversible,
            timeout_seconds=t.timeout_seconds,
            example_input=t.example_input,
        )
        for t in list_tools()
    ]


@steps_router.post(
    "/{execution_id}/steps",
    response_model=ExecutionStepResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Propose a controlled tool execution step bound by SHA-256 action hash",
)
async def create_execution_step(
    execution_id: UUID,
    payload: ExecutionStepCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExecutionStepResponse:
    return await ToolExecutionService(db).create_step(
        current_user, execution_id, payload
    )


@steps_router.get(
    "/{execution_id}/steps",
    response_model=list[ExecutionStepResponse],
    summary="List execution steps and outputs for a task execution",
)
async def list_execution_steps(
    execution_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ExecutionStepResponse]:
    return await ToolExecutionService(db).list_steps(current_user, execution_id)


@steps_router.post(
    "/{execution_id}/steps/{step_id}/decide",
    response_model=ExecutionStepResponse,
    summary="Approve or reject a pending execution step bound to expected_action_hash",
)
async def decide_execution_step(
    execution_id: UUID,
    step_id: UUID,
    payload: ExecutionStepDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExecutionStepResponse:
    return await ToolExecutionService(db).decide_step(
        current_user, execution_id, step_id, payload
    )


@steps_router.post(
    "/{execution_id}/steps/{step_id}/run",
    response_model=ExecutionStepResponse,
    summary="Execute an approved or low-risk step inside isolated workspace sandbox",
)
async def run_execution_step(
    execution_id: UUID,
    step_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExecutionStepResponse:
    return await ToolExecutionService(db).run_step(current_user, execution_id, step_id)


@steps_router.post(
    "/{execution_id}/steps/{step_id}/rollback",
    response_model=ExecutionStepResponse,
    summary="Rollback a completed reversible execution step",
)
async def rollback_execution_step(
    execution_id: UUID,
    step_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExecutionStepResponse:
    return await ToolExecutionService(db).rollback_step(
        current_user, execution_id, step_id
    )


@steps_router.post(
    "/{execution_id}/steps/{step_id}/cancel",
    response_model=ExecutionStepResponse,
    summary="Cancel a pending or awaiting_approval execution step",
)
async def cancel_execution_step(
    execution_id: UUID,
    step_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ExecutionStepResponse:
    return await ToolExecutionService(db).cancel_step(
        current_user, execution_id, step_id
    )
