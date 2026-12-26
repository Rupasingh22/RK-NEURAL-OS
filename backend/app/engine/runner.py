"""Background execution launcher and checkpoint resume runner for LangGraph runs."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.engine.events import event_bus
from app.engine.graph import (
    ExecutionCancelledError,
    OrchestrationState,
    _record_log,
    build_orchestration_graph,
)
from app.engine.llm import LLMRouter
from app.models.agent import Agent
from app.models.execution import TaskExecution
from app.models.task import Task

logger = logging.getLogger(__name__)

# Keep strong references to active asyncio tasks so they are not garbage-collected
_ACTIVE_TASKS: set[asyncio.Task[None]] = set()


async def _reset_user_running_agents(user_id: UUID) -> None:
    factory = get_session_factory()
    async with factory() as session:
        stmt = select(Agent).where(Agent.user_id == user_id, Agent.status == "running")
        for agent in (await session.execute(stmt)).scalars().all():
            agent.status = "standby"
        await session.commit()


async def run_orchestration_state(
    initial_state: OrchestrationState,
    llm_router: LLMRouter | None = None,
    settings: Settings | None = None,
) -> OrchestrationState:
    """Execute the compiled LangGraph workflow and handle cancel/error cleanup cleanly."""
    exec_id = UUID(initial_state["execution_id"])
    task_id = UUID(initial_state["task_id"])
    user_id = UUID(initial_state["user_id"])

    cfg = settings or get_settings()
    router = llm_router or LLMRouter(settings=cfg)
    compiled = build_orchestration_graph(llm_router=router, settings=cfg)

    event_bus.register_run(exec_id)
    try:
        result: OrchestrationState = await compiled.ainvoke(
            initial_state,
            config={"recursion_limit": max(20, int(initial_state.get("max_hops") or 8) * 3)},
        )
        return result
    except ExecutionCancelledError:
        logger.info("Execution %s cancelled by operator", exec_id)
        now = datetime.now(timezone.utc)
        factory = get_session_factory()
        async with factory() as session:
            execution = await session.get(TaskExecution, exec_id)
            if execution is not None:
                execution.status = "cancelled"
                execution.stage_name = "Cancelled by Operator"
                execution.completed_at = now
                if execution.started_at is not None:
                    execution.duration_ms = int((now - execution.started_at).total_seconds() * 1000)
            task = await session.get(Task, task_id)
            if task is not None:
                task.status = "cancelled"
                task.stage_summary = "Cancelled by operator"
            await session.commit()
        await _reset_user_running_agents(user_id)
        await _record_log(
            exec_id, user_id, "WARN", "orchestrator",
            "Execution cancelled cooperatively by operator request.",
        )
        await event_bus.publish(
            exec_id,
            "cancelled",
            {"execution_id": str(exec_id), "task_id": str(task_id), "status": "cancelled"},
        )
        return {**initial_state, "cancelled": True}
    except Exception as exc:
        err_msg = str(exc)
        logger.exception("Execution %s failed: %s", exec_id, err_msg)
        now = datetime.now(timezone.utc)
        factory = get_session_factory()
        async with factory() as session:
            execution = await session.get(TaskExecution, exec_id)
            if execution is not None:
                execution.status = "failed"
                execution.error_message = err_msg[:2000]
                execution.stage_name = "Execution Failed"
                execution.completed_at = now
                if execution.started_at is not None:
                    execution.duration_ms = int((now - execution.started_at).total_seconds() * 1000)
            task = await session.get(Task, task_id)
            if task is not None:
                task.status = "failed"
                task.stage_summary = f"Failed: {err_msg[:200]}"
            await session.commit()
        await _reset_user_running_agents(user_id)
        await _record_log(
            exec_id, user_id, "ERROR", "orchestrator",
            f"Execution failed: {err_msg[:400]}",
        )
        await event_bus.publish(
            exec_id,
            "failed",
            {
                "execution_id": str(exec_id),
                "task_id": str(task_id),
                "status": "failed",
                "error_message": err_msg[:500],
            },
        )
        return {**initial_state, "error": err_msg}
    finally:
        event_bus.clear_run(exec_id)


def schedule_orchestration(
    initial_state: OrchestrationState,
    llm_router: LLMRouter | None = None,
    settings: Settings | None = None,
) -> asyncio.Task[None]:
    """Schedule an orchestration run on the current event loop and retain reference."""

    async def _runner() -> None:
        await run_orchestration_state(
            initial_state=initial_state,
            llm_router=llm_router,
            settings=settings,
        )

    bg_task = asyncio.create_task(_runner())
    _ACTIVE_TASKS.add(bg_task)
    bg_task.add_done_callback(_ACTIVE_TASKS.discard)
    return bg_task
