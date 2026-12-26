"""Service orchestrating Phase 4 LangGraph runs, cancellations, retries, and approvals."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.engine.events import event_bus
from app.engine.graph import OrchestrationState, _record_log, _record_message
from app.engine.llm import resolve_provider_and_model
from app.engine.runner import schedule_orchestration
from app.models.execution import TaskExecution
from app.models.orchestration import ApprovalCheckpoint
from app.models.task import Task
from app.models.user import User
from app.models.user_preference import UserPreference
from app.repositories.execution_repository import ExecutionRepository
from app.repositories.orchestration_repository import OrchestrationRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.common import PaginatedResponse
from app.schemas.execution import TaskExecutionResponse
from app.schemas.orchestration import (
    AgentMessageResponse,
    ApprovalCheckpointResponse,
    CheckpointDecisionRequest,
    ExecuteTaskRequest,
)


class OrchestrationService:
    """High-level API service for autonomous multi-agent execution lifecycle."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.tasks = TaskRepository(session)
        self.executions = ExecutionRepository(session)
        self.orch = OrchestrationRepository(session)

    async def _get_preferences(self, user_id: UUID) -> UserPreference | None:
        stmt = select(UserPreference).where(UserPreference.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def start_execution(
        self,
        user: User,
        task_id: UUID,
        payload: ExecuteTaskRequest,
    ) -> TaskExecutionResponse:
        task = await self.tasks.get_for_user(user.id, task_id)
        if task is None:
            raise NotFoundError("Task not found")

        if task.status == "running":
            raise ConflictError("Task already has an active running execution")

        prefs = await self._get_preferences(user.id)
        settings = get_settings()

        provider_hint = payload.provider or (prefs.default_provider_slot if prefs else None)
        model_hint = payload.model or (prefs.default_model_slot if prefs else None)
        # Fail honestly with 503 if no LLM provider is configured!
        provider, model = resolve_provider_and_model(
            preferred_provider=provider_hint,
            preferred_model=model_hint,
            settings=settings,
        )

        max_hops = (
            payload.max_agent_hops
            if payload.max_agent_hops is not None
            else (prefs.max_agent_hops if prefs else 8)
        )
        require_gate = (
            payload.require_verification_gate
            if payload.require_verification_gate is not None
            else (prefs.require_verification_gate if prefs else True)
        )
        max_revisions = (
            payload.max_revisions
            if payload.max_revisions is not None
            else settings.max_revisions_per_execution
        )
        strict_schema = prefs.strict_schema_validation if prefs else True

        now = datetime.now(timezone.utc)
        execution = TaskExecution(
            task_id=task.id,
            user_id=user.id,
            agent_id=task.assigned_agent_id,
            status="running",
            stage_name="Initializing LangGraph Multi-Agent Orchestrator",
            current_node="planner",
            started_at=now,
            provider=provider,
            model=model,
        )
        self.session.add(execution)
        await self.session.flush()

        task.status = "running"
        task.progress = 5
        task.stage_summary = f"Starting autonomous pipeline ({provider}/{model})"
        await self.executions.add_log(
            execution_id=execution.id,
            user_id=user.id,
            level="INFO",
            component="orchestrator",
            message=f"Launched LangGraph execution via {provider}/{model} (max_hops={max_hops}, gate={require_gate})",
        )
        await self.session.commit()
        await self.session.refresh(execution)

        initial_state: OrchestrationState = {
            "execution_id": str(execution.id),
            "task_id": str(task.id),
            "user_id": str(user.id),
            "title": task.title,
            "description": task.description,
            "priority": task.priority,
            "provider": provider,
            "model": model,
            "max_hops": max_hops,
            "max_revisions": max_revisions,
            "require_verification_gate": require_gate,
            "strict_schema_validation": strict_schema,
            "resume_from": None,
            "approved_gates": [],
            "hop_count": 0,
            "retry_count": 0,
            "revision_count": 0,
            "total_tokens": 0,
            "paused_for_approval": False,
        }
        schedule_orchestration(initial_state=initial_state, settings=settings)
        return TaskExecutionResponse.model_validate(execution)

    async def cancel_execution(
        self, user: User, execution_id: UUID
    ) -> TaskExecutionResponse:
        execution = await self.executions.get_for_user(user.id, execution_id)
        if execution is None:
            raise NotFoundError("Execution record not found")

        if execution.status in {"completed", "failed", "cancelled"}:
            raise ConflictError(
                f"Cannot cancel execution in terminal status '{execution.status}'"
            )

        was_paused = execution.status == "awaiting_approval"
        execution.cancel_requested = True
        event_bus.request_cancel(execution.id)

        if was_paused:
            now = datetime.now(timezone.utc)
            execution.status = "cancelled"
            execution.stage_name = "Cancelled by Operator"
            execution.completed_at = now
            if execution.started_at is not None:
                execution.duration_ms = int((now - execution.started_at).total_seconds() * 1000)

            task = await self.tasks.get_for_user(user.id, execution.task_id)
            if task is not None:
                task.status = "cancelled"
                task.stage_summary = "Cancelled by operator while awaiting approval"

            # Mark any pending checkpoints rejected
            cps, _ = await self.orch.list_checkpoints_for_user(
                user.id, execution_id=execution.id, status="pending"
            )
            for cp in cps:
                cp.status = "rejected"
                cp.decision_note = "Cancelled by operator"
                cp.decided_at = now

        await self.executions.add_log(
            execution_id=execution.id,
            user_id=user.id,
            level="WARN",
            component="orchestrator",
            message="Cancellation requested by operator.",
        )
        await self.session.commit()
        await self.session.refresh(execution)

        await event_bus.publish(
            execution.id,
            "cancelled" if was_paused else "status",
            {"execution_id": str(execution.id), "status": execution.status, "cancel_requested": True},
        )
        return TaskExecutionResponse.model_validate(execution)

    async def retry_execution(
        self, user: User, execution_id: UUID
    ) -> TaskExecutionResponse:
        prior = await self.executions.get_for_user(user.id, execution_id)
        if prior is None:
            raise NotFoundError("Execution record not found")
        if prior.status not in {"failed", "cancelled"}:
            raise ConflictError("Only failed or cancelled executions can be retried")

        return await self.start_execution(
            user=user,
            task_id=prior.task_id,
            payload=ExecuteTaskRequest(provider=prior.provider, model=prior.model),
        )

    async def list_messages(
        self,
        user: User,
        execution_id: UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> PaginatedResponse[AgentMessageResponse]:
        execution = await self.executions.get_for_user(user.id, execution_id)
        if execution is None:
            raise NotFoundError("Execution record not found")
        items, total = await self.orch.list_messages_for_execution(
            user_id=user.id,
            execution_id=execution_id,
            limit=limit,
            offset=offset,
        )
        return PaginatedResponse(
            items=[AgentMessageResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def list_checkpoints(
        self,
        user: User,
        execution_id: UUID | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[ApprovalCheckpointResponse]:
        if execution_id is not None:
            execution = await self.executions.get_for_user(user.id, execution_id)
            if execution is None:
                raise NotFoundError("Execution record not found")
        items, total = await self.orch.list_checkpoints_for_user(
            user_id=user.id,
            execution_id=execution_id,
            status=status,
            limit=limit,
            offset=offset,
        )
        return PaginatedResponse(
            items=[ApprovalCheckpointResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def decide_checkpoint(
        self,
        user: User,
        execution_id: UUID,
        checkpoint_id: UUID,
        payload: CheckpointDecisionRequest,
    ) -> ApprovalCheckpointResponse:
        execution = await self.executions.get_for_user(user.id, execution_id)
        if execution is None:
            raise NotFoundError("Execution record not found")

        cp = await self.orch.get_checkpoint_for_user(user.id, execution_id, checkpoint_id)
        if cp is None:
            raise NotFoundError("Approval checkpoint not found")
        if cp.status != "pending":
            raise ConflictError(f"Checkpoint already decided ('{cp.status}')")

        task = await self.tasks.get_for_user(user.id, execution.task_id)
        if task is None:
            raise NotFoundError("Parent task not found")

        now = datetime.now(timezone.utc)
        cp.status = "approved" if payload.decision == "approve" else "rejected"
        cp.decision_note = (payload.note or "").strip() or None
        cp.decided_at = now

        if payload.decision == "reject":
            execution.status = "cancelled"
            execution.stage_name = f"Rejected at checkpoint ({cp.checkpoint_key})"
            execution.completed_at = now
            if execution.started_at is not None:
                execution.duration_ms = int((now - execution.started_at).total_seconds() * 1000)
            task.status = "cancelled"
            task.stage_summary = f"Operator rejected checkpoint: {cp.title}"
            await self.session.commit()
            await self.session.refresh(cp)
            await _record_log(
                execution.id, user.id, "WARN", "orchestrator.gate",
                f"Operator rejected checkpoint '{cp.checkpoint_key}'",
                cp.decision_note,
            )
            await _record_message(
                execution_id=execution.id,
                task_id=task.id,
                user_id=user.id,
                from_agent=None,
                to_agent=None,
                from_codename="OPERATOR",
                to_codename="ORCHESTRATOR",
                message_type="approval_decision",
                stage_name=cp.stage_name,
                content=f"Rejected checkpoint '{cp.checkpoint_key}': {cp.decision_note or 'No note provided.'}",
                payload={"checkpoint_id": str(cp.id), "decision": "reject"},
            )
            await event_bus.publish(
                execution.id, "cancelled",
                {"execution_id": str(execution.id), "status": "cancelled", "checkpoint_id": str(cp.id)},
            )
            return ApprovalCheckpointResponse.model_validate(cp)

        # Approved: reload snapshot from PostgreSQL and resume LangGraph!
        settings = get_settings()
        prefs = await self._get_preferences(user.id)
        provider, model = resolve_provider_and_model(
            preferred_provider=execution.provider or (prefs.default_provider_slot if prefs else None),
            preferred_model=execution.model or (prefs.default_model_slot if prefs else None),
            settings=settings,
        )

        snapshot = dict(execution.output_payload or {})
        approved_gates = list(snapshot.get("approved_gates") or [])
        if cp.checkpoint_key not in approved_gates:
            approved_gates.append(cp.checkpoint_key)
        resume_from = snapshot.get("resume_from") or (
            "finalize" if cp.checkpoint_key == "verification_release_gate" else "research"
        )

        execution.status = "running"
        execution.stage_name = f"Resuming from checkpoint ({resume_from})"
        execution.current_node = resume_from
        execution.cancel_requested = False
        task.status = "running"
        task.stage_summary = f"Approved checkpoint · Resuming {resume_from}"

        await self.session.commit()
        await self.session.refresh(cp)

        await _record_log(
            execution.id, user.id, "INFO", "orchestrator.gate",
            f"Operator approved checkpoint '{cp.checkpoint_key}'; resuming at '{resume_from}'",
            cp.decision_note,
        )
        await _record_message(
            execution_id=execution.id,
            task_id=task.id,
            user_id=user.id,
            from_agent=None,
            to_agent=None,
            from_codename="OPERATOR",
            to_codename="ORCHESTRATOR",
            message_type="approval_decision",
            stage_name=cp.stage_name,
            content=f"Approved checkpoint '{cp.checkpoint_key}': {cp.decision_note or 'Proceeding.'}",
            payload={"checkpoint_id": str(cp.id), "decision": "approve", "resume_from": resume_from},
        )

        resume_state: OrchestrationState = {
            "execution_id": str(execution.id),
            "task_id": str(task.id),
            "user_id": str(user.id),
            "title": task.title,
            "description": task.description,
            "priority": task.priority,
            "provider": provider,
            "model": model,
            "max_hops": prefs.max_agent_hops if prefs else 8,
            "max_revisions": settings.max_revisions_per_execution,
            "require_verification_gate": prefs.require_verification_gate if prefs else True,
            "strict_schema_validation": prefs.strict_schema_validation if prefs else True,
            "resume_from": resume_from,
            "approved_gates": approved_gates,
            "hop_count": int(snapshot.get("hop_count") or execution.hop_count or 0),
            "retry_count": int(snapshot.get("retry_count") or execution.retry_count or 0),
            "revision_count": int(snapshot.get("revision_count") or 0),
            "total_tokens": int(snapshot.get("total_tokens") or execution.total_tokens or 0),
            "paused_for_approval": False,
            "context": snapshot.get("context") or {"memories": [], "documents": []},
            "plan": snapshot.get("plan"),
            "research": snapshot.get("research"),
            "analysis": snapshot.get("analysis"),
            "artifact": snapshot.get("artifact"),
            "verification": snapshot.get("verification"),
            "persisted_memory_ids": list(snapshot.get("persisted_memory_ids") or []),
        }
        schedule_orchestration(initial_state=resume_state, settings=settings)
        return ApprovalCheckpointResponse.model_validate(cp)
