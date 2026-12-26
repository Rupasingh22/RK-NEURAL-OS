"""Phase 7 service for controlled, approval-bound tool execution with rollback and audit logs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

APPROVAL_TTL_SECONDS = 24 * 3600  # Approvals expire after 24 hours
import time
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.engine.tools import (
    compute_action_hash,
    execute_tool,
    get_tool,
    rollback_workspace_write,
)
from app.models.execution import ExecutionLog, TaskExecution
from app.models.execution_step import ExecutionStep
from app.models.user import User
from app.schemas.tool_execution import (
    ExecutionStepCreateRequest,
    ExecutionStepDecisionRequest,
    ExecutionStepResponse,
)


class ToolExecutionService:
    """Manages user-isolated execution steps with SHA-256 approval binding and sandboxing."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _get_owned_execution(self, user: User, execution_id: UUID) -> TaskExecution:
        execution = (
            await self.session.execute(
                select(TaskExecution).where(
                    TaskExecution.id == execution_id,
                    TaskExecution.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if execution is None:
            raise NotFoundError("Execution record not found")
        return execution

    async def _get_owned_step(
        self, user: User, execution_id: UUID, step_id: UUID
    ) -> ExecutionStep:
        step = (
            await self.session.execute(
                select(ExecutionStep).where(
                    ExecutionStep.id == step_id,
                    ExecutionStep.execution_id == execution_id,
                    ExecutionStep.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if step is None:
            raise NotFoundError("Execution step not found")
        return step

    async def _log(
        self,
        execution_id: UUID,
        user_id: UUID,
        level: str,
        message: str,
        detail: str | None = None,
    ) -> None:
        self.session.add(
            ExecutionLog(
                execution_id=execution_id,
                user_id=user_id,
                level=level,
                component="EXEC-08",
                message=message,
                detail=detail,
            )
        )

    async def create_step(
        self,
        user: User,
        execution_id: UUID,
        payload: ExecutionStepCreateRequest,
    ) -> ExecutionStepResponse:
        await self._get_owned_execution(user, execution_id)
        tool = get_tool(payload.tool_name)

        if payload.idempotency_key:
            existing = (
                await self.session.execute(
                    select(ExecutionStep).where(
                        ExecutionStep.execution_id == execution_id,
                        ExecutionStep.idempotency_key == payload.idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return ExecutionStepResponse.model_validate(existing)

        count = int(
            (
                await self.session.execute(
                    select(func.count(ExecutionStep.id)).where(
                        ExecutionStep.execution_id == execution_id
                    )
                )
            ).scalar_one()
        )
        action_hash = compute_action_hash(tool.name, payload.input_payload)
        step = ExecutionStep(
            execution_id=execution_id,
            user_id=user.id,
            step_order=count + 1,
            tool_name=tool.name,
            risk_level=tool.risk_level,
            status="awaiting_approval" if tool.requires_approval else "pending",
            input_payload=dict(payload.input_payload),
            action_hash=action_hash,
            requires_approval=tool.requires_approval,
            reversible=tool.reversible,
            max_attempts=payload.max_attempts,
            idempotency_key=payload.idempotency_key,
        )
        self.session.add(step)
        await self._log(
            execution_id,
            user.id,
            "WARN" if tool.requires_approval else "INFO",
            f"Proposed step #{count + 1}: {tool.name} (risk={tool.risk_level}, hash={action_hash[:12]})",
        )
        await self.session.commit()
        await self.session.refresh(step)
        return ExecutionStepResponse.model_validate(step)

    async def list_steps(
        self, user: User, execution_id: UUID
    ) -> list[ExecutionStepResponse]:
        await self._get_owned_execution(user, execution_id)
        rows = list(
            (
                await self.session.execute(
                    select(ExecutionStep)
                    .where(
                        ExecutionStep.execution_id == execution_id,
                        ExecutionStep.user_id == user.id,
                    )
                    .order_by(ExecutionStep.step_order.asc(), ExecutionStep.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [ExecutionStepResponse.model_validate(r) for r in rows]

    async def decide_step(
        self,
        user: User,
        execution_id: UUID,
        step_id: UUID,
        payload: ExecutionStepDecisionRequest,
    ) -> ExecutionStepResponse:
        step = await self._get_owned_step(user, execution_id, step_id)
        if step.status != "awaiting_approval":
            raise ConflictError(f"Step cannot be decided in status '{step.status}'")
        if step.action_hash != payload.expected_action_hash:
            raise ConflictError(
                "Approval hash mismatch: action parameters no longer match the proposed hash"
            )

        now = datetime.now(timezone.utc)
        step.decision_note = (payload.note or "").strip() or None
        if payload.decision == "approve":
            step.status = "approved"
            step.approved_at = now
            await self._log(
                execution_id,
                user.id,
                "INFO",
                f"Operator approved step #{step.step_order} ({step.tool_name}, hash={step.action_hash[:12]})",
                step.decision_note,
            )
        else:
            step.status = "rejected"
            await self._log(
                execution_id,
                user.id,
                "WARN",
                f"Operator rejected step #{step.step_order} ({step.tool_name})",
                step.decision_note,
            )

        await self.session.commit()
        await self.session.refresh(step)
        return ExecutionStepResponse.model_validate(step)

    async def run_step(
        self,
        user: User,
        execution_id: UUID,
        step_id: UUID,
    ) -> ExecutionStepResponse:
        step = await self._get_owned_step(user, execution_id, step_id)

        if step.status == "completed":
            return ExecutionStepResponse.model_validate(step)
        if step.status == "rejected":
            raise ForbiddenError("Rejected execution step cannot be run")
        if step.status == "cancelled":
            raise ForbiddenError("Cancelled execution step cannot be run")
        if step.requires_approval and step.approved_at is None:
            raise ForbiddenError(
                f"Step '{step.tool_name}' ({step.risk_level} risk) requires explicit operator approval before execution"
            )
        if step.requires_approval and step.approved_at is not None:
            age = datetime.now(timezone.utc) - step.approved_at
            if age > timedelta(seconds=APPROVAL_TTL_SECONDS):
                step.status = "expired"
                await self._log(
                    execution_id,
                    user.id,
                    "WARN",
                    f"Approval expired for step #{step.step_order} ({step.tool_name})",
                )
                await self.session.commit()
                raise ForbiddenError(
                    "Approval has expired; propose a new step or re-approve before execution"
                )
        if step.attempt_count >= step.max_attempts:
            raise ConflictError(
                f"Step exhausted retry limit ({step.attempt_count}/{step.max_attempts})"
            )

        step.status = "running"
        step.attempt_count += 1
        started = time.perf_counter()
        try:
            output = await execute_tool(step.tool_name, step.input_payload, user.id)
            step.duration_ms = int((time.perf_counter() - started) * 1000)
            step.output_payload = output
            step.status = "completed"
            step.error_message = None
            await self._log(
                execution_id,
                user.id,
                "INFO",
                f"Executed step #{step.step_order} ({step.tool_name}) in {step.duration_ms}ms",
            )
        except AppError as exc:
            step.duration_ms = int((time.perf_counter() - started) * 1000)
            step.status = "failed"
            step.error_message = exc.message
            await self._log(
                execution_id,
                user.id,
                "ERROR",
                f"Step #{step.step_order} ({step.tool_name}) failed: {exc.message}",
            )
        except Exception as exc:
            step.duration_ms = int((time.perf_counter() - started) * 1000)
            step.status = "failed"
            step.error_message = str(exc)
            await self._log(
                execution_id,
                user.id,
                "ERROR",
                f"Step #{step.step_order} ({step.tool_name}) error: {exc}",
            )

        await self.session.commit()
        await self.session.refresh(step)
        return ExecutionStepResponse.model_validate(step)

    async def rollback_step(
        self,
        user: User,
        execution_id: UUID,
        step_id: UUID,
    ) -> ExecutionStepResponse:
        step = await self._get_owned_step(user, execution_id, step_id)
        if step.status != "completed":
            raise ConflictError("Only completed steps can be rolled back")
        if not step.reversible or step.tool_name != "workspace_write_file":
            raise ConflictError(
                f"Step '{step.tool_name}' is not reversible and cannot be rolled back automatically"
            )

        result = rollback_workspace_write(user.id, step.output_payload or {})
        step.status = "rolled_back"
        merged = dict(step.output_payload or {})
        merged["rollback"] = result
        step.output_payload = merged
        await self._log(
            execution_id,
            user.id,
            "WARN",
            f"Rolled back step #{step.step_order} ({step.tool_name}): {result.get('action')}",
        )
        await self.session.commit()
        await self.session.refresh(step)
        return ExecutionStepResponse.model_validate(step)

    async def cancel_step(
        self,
        user: User,
        execution_id: UUID,
        step_id: UUID,
    ) -> ExecutionStepResponse:
        step = await self._get_owned_step(user, execution_id, step_id)
        if step.status in {"completed", "rolled_back", "rejected", "cancelled"}:
            raise ConflictError(f"Step cannot be cancelled in status '{step.status}'")
        step.status = "cancelled"
        await self._log(
            execution_id,
            user.id,
            "WARN",
            f"Operator cancelled step #{step.step_order} ({step.tool_name})",
        )
        await self.session.commit()
        await self.session.refresh(step)
        return ExecutionStepResponse.model_validate(step)
