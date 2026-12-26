"""Real LangGraph multi-agent orchestration workflow for RK-NEURAL OS (Phase 4).

Connects all 5 user-configured agents (PLAN-01, RSRCH-02, ANLYT-03, SYNTH-04,
VERIF-05) with typed state transitions, conditional revision loops, hop/retry
limits, cooperative cancellation, human-in-the-loop approval checkpoints,
context-aware memory/document retrieval, and PostgreSQL-persisted messages/logs.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import logging
import re
from typing import Any, Literal, TypedDict
from uuid import UUID

from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.engine.context import retrieve_relevant_context
from app.engine.events import event_bus
from app.engine.llm import LLMRequest, LLMRouter, extract_json_object
from app.models.agent import Agent
from app.models.execution import TaskExecution
from app.models.memory import MemoryEntry
from app.models.orchestration import AgentMessage, ApprovalCheckpoint
from app.models.task import Task
from app.models.user_preference import UserPreference

logger = logging.getLogger(__name__)


class ExecutionCancelledError(Exception):
    """Raised internally when cooperative task cancellation is requested."""


class OrchestrationState(TypedDict, total=False):
    """Typed state passed through the LangGraph multi-agent StateGraph."""

    execution_id: str
    task_id: str
    user_id: str
    title: str
    description: str
    priority: str
    provider: str
    model: str
    max_hops: int
    max_revisions: int
    require_verification_gate: bool
    strict_schema_validation: bool
    resume_from: str | None
    approved_gates: list[str]
    hop_count: int
    retry_count: int
    revision_count: int
    total_tokens: int
    paused_for_approval: bool
    active_checkpoint_id: str | None
    route_to_writer: bool
    cancelled: bool
    error: str | None
    context: dict[str, list[dict[str, Any]]]
    plan: dict[str, Any]
    research: dict[str, Any]
    analysis: dict[str, Any]
    reasoning: dict[str, Any]
    coding: dict[str, Any]
    execution_plan: dict[str, Any]
    memory_summary: dict[str, Any]
    active_specialists: list[str]
    artifact: dict[str, Any]
    verification: dict[str, Any]
    persisted_memory_ids: list[str]
    result_summary: str


STAGE_ORDER_MAP = {
    "coordinator": (8, "Stage 0: Dynamic Routing (COORD-00)"),
    "planner": (15, "Stage 1: Intent & Graph Planning (PLAN-01)"),
    "plan_approval_gate": (22, "Checkpoint: High-Risk Plan Approval Required"),
    "research": (38, "Stage 2: Evidence & Corpus Retrieval (RSRCH-02)"),
    "analysis": (52, "Stage 3: Analytical Synthesis (ANLYT-03)"),
    "specialists": (64, "Stage 3b: Specialist Agents (REAS-06 / CODE-07 / EXEC-08)"),
    "writer": (76, "Stage 4: Artifact Generation (SYNTH-04)"),
    "verification": (88, "Stage 5: Verification & Release Gate (VERIF-05)"),
    "memory": (92, "Stage 5b: Memory Curation (MEM-09)"),
    "release_approval_gate": (95, "Checkpoint: Final Release Approval Required"),
    "finalize": (100, "Completed · Multi-Agent Output Persisted"),
}


def select_specialist_agents(title: str, description: str) -> list[str]:
    """Deterministically select optional Phase 5 specialist agents using word boundaries."""
    text = f"{title} {description}".lower()
    selected: list[str] = []
    coding_patterns = (
        r"\bcode\b", r"\bcoding\b", r"\bimplement\b", r"\brefactor\b",
        r"\bapi endpoint\b", r"\bfunction\b", r"\bpython\b", r"\btypescript\b",
        r"\bsql\b", r"\bbug\b", r"\bunit test\b",
    )
    reasoning_patterns = (
        r"\breason\b", r"\breasoning\b", r"\bprove\b", r"\bhypothesis\b",
        r"\blogic\b", r"\bdeduce\b", r"\bcounterfactual\b", r"\bedge case\b",
        r"\btrade-off\b",
    )
    execution_patterns = (
        r"\bdry run\b", r"\bdry-run\b", r"\bexecute\b", r"\brollout\b",
        r"\bdeploy\b", r"\bmigration step\b", r"\brunbook\b", r"\bchecklist\b",
    )
    if any(re.search(p, text) for p in coding_patterns):
        selected.append("coding")
    if any(re.search(p, text) for p in reasoning_patterns):
        selected.append("reasoning")
    if any(re.search(p, text) for p in execution_patterns):
        selected.append("execution")
    return selected

SENSITIVE_KEYWORDS = (
    "delete ",
    "drop table",
    "production deploy",
    "send email",
    "transfer funds",
    "wire transfer",
    "api key",
    "rotate secret",
    "external webhook",
    "publish publicly",
    "terminate",
)


def _detect_sensitive_intent(title: str, description: str, priority: str) -> tuple[bool, str]:
    combined = f"{title} {description}".lower()
    for keyword in SENSITIVE_KEYWORDS:
        if keyword in combined:
            return True, f"Detected sensitive or external action keyword: '{keyword.strip()}'"
    if priority == "critical":
        return True, "Critical-priority task requires operator checkpoint before downstream execution."
    return False, ""


def _build_default_plan_fallback(
    title: str, description: str, sensitive: bool, sensitive_reason: str
) -> dict[str, Any]:
    return {
        "objective_summary": title,
        "subtasks": [
            {"id": "S1", "owner": "RSRCH-02", "action": f"Gather relevant context for: {title}"},
            {"id": "S2", "owner": "ANLYT-03", "action": "Analyze constraints, risks, and trade-offs"},
            {"id": "S3", "owner": "SYNTH-04", "action": f"Draft structured deliverable addressing: {description[:140]}"},
            {"id": "S4", "owner": "VERIF-05", "action": "Verify completeness, accuracy, and grounding"},
        ],
        "success_criteria": ["Directly satisfies task objective", "Cites available context accurately"],
        "requires_human_approval": sensitive,
        "approval_reason": sensitive_reason,
        "risk_level": "high" if sensitive else "low",
    }


def _safe_json_preview(data: Any, limit: int = 1200) -> str:
    try:
        raw = json.dumps(data, ensure_ascii=False)
    except (TypeError, ValueError):
        raw = str(data)
    return raw[:limit]


async def _load_runtime_bundle(user_id: UUID) -> tuple[dict[str, Agent], UserPreference | None]:
    factory = get_session_factory()
    async with factory() as session:
        agents_stmt = (
            select(Agent)
            .where(Agent.user_id == user_id)
            .options(selectinload(Agent.configuration))
        )
        agents = list((await session.execute(agents_stmt)).scalars().all())
        by_role = {a.role_key: a for a in agents}
        pref_stmt = select(UserPreference).where(UserPreference.user_id == user_id)
        pref = (await session.execute(pref_stmt)).scalar_one_or_none()
        return by_role, pref


async def _check_cancel(execution_id: UUID) -> None:
    if event_bus.is_cancelled(execution_id):
        raise ExecutionCancelledError("Cancellation requested by operator")
    factory = get_session_factory()
    async with factory() as session:
        stmt = select(TaskExecution.cancel_requested).where(TaskExecution.id == execution_id)
        flag = (await session.execute(stmt)).scalar_one_or_none()
        if flag:
            event_bus.request_cancel(execution_id)
            raise ExecutionCancelledError("Cancellation requested by operator")


async def _record_log(
    execution_id: UUID,
    user_id: UUID,
    level: str,
    component: str,
    message: str,
    detail: str | None = None,
) -> None:
    factory = get_session_factory()
    async with factory() as session:
        from app.models.execution import ExecutionLog

        log = ExecutionLog(
            execution_id=execution_id,
            user_id=user_id,
            level=level,
            component=component,
            message=message,
            detail=detail,
        )
        session.add(log)
        await session.commit()
        await session.refresh(log)
        payload = {
            "id": str(log.id),
            "execution_id": str(execution_id),
            "level": log.level,
            "component": log.component,
            "message": log.message,
            "detail": log.detail,
            "created_at": log.created_at.isoformat(),
        }
    await event_bus.publish(execution_id, "log", payload)


async def _record_message(
    execution_id: UUID,
    task_id: UUID,
    user_id: UUID,
    from_agent: Agent | None,
    to_agent: Agent | None,
    from_codename: str,
    to_codename: str,
    message_type: str,
    stage_name: str,
    content: str,
    payload: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    correlation_id: str | None = None,
    delivery_status: str = "delivered",
) -> AgentMessage:
    factory = get_session_factory()
    async with factory() as session:
        if idempotency_key:
            existing = (
                await session.execute(
                    select(AgentMessage).where(
                        AgentMessage.execution_id == execution_id,
                        AgentMessage.idempotency_key == idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return existing

        msg = AgentMessage(
            execution_id=execution_id,
            task_id=task_id,
            user_id=user_id,
            from_agent_id=from_agent.id if from_agent else None,
            to_agent_id=to_agent.id if to_agent else None,
            from_codename=from_codename,
            to_codename=to_codename,
            message_type=message_type,
            stage_name=stage_name,
            content=content,
            payload=payload or {},
            idempotency_key=idempotency_key,
            correlation_id=correlation_id or str(execution_id)[:12],
            delivery_status=delivery_status,
        )
        session.add(msg)
        await session.commit()
        await session.refresh(msg)
        event_data = {
            "id": str(msg.id),
            "execution_id": str(execution_id),
            "task_id": str(task_id),
            "from_codename": msg.from_codename,
            "to_codename": msg.to_codename,
            "message_type": msg.message_type,
            "stage_name": msg.stage_name,
            "content": msg.content,
            "payload": msg.payload,
            "idempotency_key": msg.idempotency_key,
            "correlation_id": msg.correlation_id,
            "delivery_status": msg.delivery_status,
            "created_at": msg.created_at.isoformat(),
        }
    await event_bus.publish(execution_id, "agent_message", event_data)
    return msg


async def _set_agent_status(agent: Agent | None, status: str) -> None:
    if agent is None:
        return
    factory = get_session_factory()
    async with factory() as session:
        db_agent = await session.get(Agent, agent.id)
        if db_agent is not None:
            db_agent.status = status
            await session.commit()


async def _sync_progress(
    execution_id: UUID,
    task_id: UUID,
    node_key: str,
    state: OrchestrationState,
    status: str = "running",
    task_status: str | None = None,
) -> None:
    progress, stage_label = STAGE_ORDER_MAP.get(node_key, (50, node_key))
    snapshot = _build_serializable_snapshot(state)
    factory = get_session_factory()
    async with factory() as session:
        execution = await session.get(TaskExecution, execution_id)
        if execution is not None:
            execution.status = status
            execution.stage_name = stage_label[:120]
            execution.current_node = node_key
            execution.hop_count = int(state.get("hop_count") or 0)
            execution.retry_count = int(state.get("retry_count") or 0)
            execution.total_tokens = int(state.get("total_tokens") or 0)
            execution.output_payload = snapshot
        task = await session.get(Task, task_id)
        if task is not None:
            task.progress = progress
            task.stage_summary = stage_label[:255]
            if task_status:
                task.status = task_status
        await session.commit()

    await event_bus.publish(
        execution_id,
        "status",
        {
            "execution_id": str(execution_id),
            "task_id": str(task_id),
            "status": status,
            "task_status": task_status or "running",
            "node": node_key,
            "stage_name": stage_label,
            "progress": progress,
            "hop_count": int(state.get("hop_count") or 0),
            "retry_count": int(state.get("retry_count") or 0),
            "total_tokens": int(state.get("total_tokens") or 0),
        },
    )


async def _create_checkpoint(
    execution_id: UUID,
    task_id: UUID,
    user_id: UUID,
    checkpoint_key: str,
    stage_name: str,
    action_type: str,
    title: str,
    summary: str,
    proposed_payload: dict[str, Any],
) -> ApprovalCheckpoint:
    factory = get_session_factory()
    async with factory() as session:
        cp = ApprovalCheckpoint(
            execution_id=execution_id,
            task_id=task_id,
            user_id=user_id,
            checkpoint_key=checkpoint_key,
            stage_name=stage_name,
            action_type=action_type,
            title=title[:200],
            summary=summary,
            proposed_payload=proposed_payload,
            status="pending",
        )
        session.add(cp)
        await session.commit()
        await session.refresh(cp)
        event_data = {
            "id": str(cp.id),
            "execution_id": str(execution_id),
            "task_id": str(task_id),
            "checkpoint_key": cp.checkpoint_key,
            "stage_name": cp.stage_name,
            "action_type": cp.action_type,
            "title": cp.title,
            "summary": cp.summary,
            "status": cp.status,
            "created_at": cp.created_at.isoformat(),
        }
    await event_bus.publish(execution_id, "checkpoint", event_data)
    return cp


def _build_serializable_snapshot(state: OrchestrationState) -> dict[str, Any]:
    return {
        "resume_from": state.get("resume_from"),
        "approved_gates": list(state.get("approved_gates") or []),
        "context": state.get("context") or {"memories": [], "documents": []},
        "plan": state.get("plan"),
        "research": state.get("research"),
        "analysis": state.get("analysis"),
        "reasoning": state.get("reasoning"),
        "coding": state.get("coding"),
        "execution_plan": state.get("execution_plan"),
        "memory_summary": state.get("memory_summary"),
        "active_specialists": list(state.get("active_specialists") or []),
        "artifact": state.get("artifact"),
        "verification": state.get("verification"),
        "persisted_memory_ids": list(state.get("persisted_memory_ids") or []),
        "result_summary": state.get("result_summary"),
        "hop_count": int(state.get("hop_count") or 0),
        "retry_count": int(state.get("retry_count") or 0),
        "revision_count": int(state.get("revision_count") or 0),
        "total_tokens": int(state.get("total_tokens") or 0),
        "active_checkpoint_id": state.get("active_checkpoint_id"),
    }


def _agent_params(agent: Agent | None, default_temp: float, default_max: int) -> tuple[float, int]:
    if agent is None or agent.configuration is None:
        return default_temp, default_max
    return float(agent.configuration.temperature), int(agent.configuration.max_tokens)


def _agent_tool_enabled(agent: Agent | None, tool_key: str, default: bool = True) -> bool:
    if agent is None or agent.configuration is None:
        return default
    return bool((agent.configuration.tool_access or {}).get(tool_key, default))


def build_orchestration_graph(
    llm_router: LLMRouter,
    settings: Settings | None = None,
):
    """Compile and return the LangGraph StateGraph for multi-agent execution."""
    cfg = settings or get_settings()

    def _entry_router(state: OrchestrationState) -> str:
        target = state.get("resume_from")
        mapping = {
            "planner": "planner_step",
            "research": "research_step",
            "analysis": "analysis_step",
            "specialists": "specialists_step",
            "writer": "writer_step",
            "verification": "verification_step",
            "finalize": "finalize_step",
        }
        return mapping.get(target or "", "planner_step")

    async def planner_node(state: OrchestrationState) -> dict[str, Any]:
        exec_id = UUID(state["execution_id"])
        task_id = UUID(state["task_id"])
        user_id = UUID(state["user_id"])
        await _check_cancel(exec_id)

        agents_by_role, _ = await _load_runtime_bundle(user_id)
        planner = agents_by_role.get("planner")
        researcher = agents_by_role.get("research")

        hop = int(state.get("hop_count") or 0) + 1
        max_hops = int(state.get("max_hops") or 8)
        if hop > max_hops:
            raise RuntimeError(f"Execution exceeded max_agent_hops limit ({max_hops})")

        next_state: OrchestrationState = {**state, "hop_count": hop}
        await _sync_progress(exec_id, task_id, "planner", next_state)
        await _set_agent_status(planner, "running")

        sensitive, sensitive_reason = _detect_sensitive_intent(
            state["title"], state["description"], state["priority"]
        )

        temp, max_tokens = _agent_params(planner, 0.2, 1536)
        retries_added = 0
        tokens_added = 0

        try:
            if planner is not None and not planner.enabled:
                plan = _build_default_plan_fallback(
                    state["title"], state["description"], sensitive, sensitive_reason
                )
                await _record_log(
                    exec_id, user_id, "WARN", "PLAN-01",
                    "Planner Agent disabled; using structural default decomposition."
                )
            else:
                async def on_retry(attempt: int, err: str) -> None:
                    nonlocal retries_added
                    retries_added += 1
                    await _record_log(exec_id, user_id, "WARN", "PLAN-01", f"LLM retry #{attempt}", err)

                resp = await llm_router.complete(
                    LLMRequest(
                        system_prompt=(
                            "You are PLAN-01, the Strategic Decomposition & DAG Architect in RK-NEURAL OS. "
                            "Decompose the user's objective into a clear JSON execution plan for RSRCH-02 (Research), "
                            "ANLYT-03 (Analysis), SYNTH-04 (Writer), and VERIF-05 (Verification). "
                            "Return ONLY a JSON object with keys: "
                            "objective_summary (str), subtasks (list of {id, owner, action}), "
                            "success_criteria (list of str), risk_level ('low'|'medium'|'high'), "
                            "requires_human_approval (bool), approval_reason (str)."
                        ),
                        user_prompt=(
                            f"Title: {state['title']}\n"
                            f"Priority: {state['priority']}\n"
                            f"Description:\n{state['description']}"
                        ),
                        provider=state["provider"],
                        model=state["model"],
                        temperature=temp,
                        max_tokens=min(max_tokens, 2048),
                        json_mode=True,
                    ),
                    on_retry=on_retry,
                )
                tokens_added = resp.total_tokens
                try:
                    plan = extract_json_object(resp.text)
                except ValueError as exc:
                    if state.get("strict_schema_validation", True):
                        raise RuntimeError(f"PLAN-01 returned invalid JSON schema: {exc}") from exc
                    plan = _build_default_plan_fallback(
                        state["title"], state["description"], sensitive, sensitive_reason
                    )
                    plan["raw_response"] = resp.text[:2000]

                if sensitive and not plan.get("requires_human_approval"):
                    plan["requires_human_approval"] = True
                    plan["approval_reason"] = sensitive_reason
                    plan["risk_level"] = "high"

                await _record_log(
                    exec_id, user_id, "INFO", "PLAN-01",
                    f"Plan generated ({len(plan.get('subtasks', []))} subtasks, risk={plan.get('risk_level', 'low')}, {resp.total_tokens} tok, {resp.latency_ms}ms)",
                    _safe_json_preview(plan),
                )
        finally:
            await _set_agent_status(planner, "standby")

        await _record_message(
            execution_id=exec_id,
            task_id=task_id,
            user_id=user_id,
            from_agent=planner,
            to_agent=researcher,
            from_codename="PLAN-01",
            to_codename="RSRCH-02",
            message_type="delegation",
            stage_name="planner",
            content=f"Delegated plan with {len(plan.get('subtasks', []))} subtasks: {plan.get('objective_summary', state['title'])}",
            payload={"plan": plan},
        )

        return {
            "plan": plan,
            "hop_count": hop,
            "retry_count": int(state.get("retry_count") or 0) + retries_added,
            "total_tokens": int(state.get("total_tokens") or 0) + tokens_added,
        }

    async def plan_approval_gate_node(state: OrchestrationState) -> dict[str, Any]:
        exec_id = UUID(state["execution_id"])
        task_id = UUID(state["task_id"])
        user_id = UUID(state["user_id"])
        await _check_cancel(exec_id)

        approved_gates = list(state.get("approved_gates") or [])
        plan = state.get("plan") or {}
        if not plan.get("requires_human_approval") or "high_risk_plan_gate" in approved_gates:
            return {"paused_for_approval": False}

        agents_by_role, _ = await _load_runtime_bundle(user_id)
        planner = agents_by_role.get("planner")
        reason = plan.get("approval_reason") or "Planner flagged sensitive or high-risk execution."

        updated_state: OrchestrationState = {**state, "resume_from": "research"}
        cp = await _create_checkpoint(
            execution_id=exec_id,
            task_id=task_id,
            user_id=user_id,
            checkpoint_key="high_risk_plan_gate",
            stage_name="planner",
            action_type="high_impact_plan",
            title=f"Approve execution plan for '{state['title'][:120]}'",
            summary=reason,
            proposed_payload={"plan": plan, "priority": state["priority"]},
        )
        updated_state["active_checkpoint_id"] = str(cp.id)
        await _record_log(
            exec_id, user_id, "WARN", "orchestrator.gate",
            f"Execution paused awaiting operator approval ({cp.checkpoint_key})",
            reason,
        )
        await _record_message(
            execution_id=exec_id,
            task_id=task_id,
            user_id=user_id,
            from_agent=planner,
            to_agent=None,
            from_codename="PLAN-01",
            to_codename="OPERATOR",
            message_type="approval_request",
            stage_name="plan_approval_gate",
            content=f"Human approval requested before proceeding: {reason}",
            payload={"checkpoint_id": str(cp.id)},
        )
        await _sync_progress(
            exec_id, task_id, "plan_approval_gate", updated_state,
            status="awaiting_approval", task_status="running",
        )
        return {
            "paused_for_approval": True,
            "active_checkpoint_id": str(cp.id),
            "resume_from": "research",
        }

    def _after_plan_gate(
        state: OrchestrationState,
    ) -> Literal["research_step", "__end__"]:
        return "__end__" if state.get("paused_for_approval") else "research_step"

    async def research_node(state: OrchestrationState) -> dict[str, Any]:
        exec_id = UUID(state["execution_id"])
        task_id = UUID(state["task_id"])
        user_id = UUID(state["user_id"])
        await _check_cancel(exec_id)

        agents_by_role, _ = await _load_runtime_bundle(user_id)
        researcher = agents_by_role.get("research")
        analyst = agents_by_role.get("analysis")

        hop = int(state.get("hop_count") or 0) + 1
        max_hops = int(state.get("max_hops") or 8)
        if hop > max_hops:
            raise RuntimeError(f"Execution exceeded max_agent_hops limit ({max_hops})")

        include_mem = _agent_tool_enabled(researcher, "memory_center", True)
        include_docs = _agent_tool_enabled(researcher, "knowledge_hub", True)

        factory = get_session_factory()
        async with factory() as session:
            context = await retrieve_relevant_context(
                session=session,
                user_id=user_id,
                query_text=f"{state['title']} {state['description']}",
                include_memories=include_mem,
                include_documents=include_docs,
            )

        await _record_log(
            exec_id, user_id, "INFO", "RSRCH-02",
            f"Retrieved context: {len(context['memories'])} memory entry(s), {len(context['documents'])} document(s)",
        )

        next_state: OrchestrationState = {**state, "hop_count": hop, "context": context}
        await _sync_progress(exec_id, task_id, "research", next_state)
        await _set_agent_status(researcher, "running")

        temp, max_tokens = _agent_params(researcher, 0.1, 2048)
        retries_added = 0
        tokens_added = 0

        try:
            if researcher is not None and not researcher.enabled:
                research = {
                    "evidence_summary": "Research Agent disabled; passing retrieved context directly.",
                    "key_findings": [m["content"] for m in context["memories"][:3]],
                    "citations": [d["file_name"] for d in context["documents"]],
                    "information_gaps": ["RSRCH-02 LLM synthesis skipped (agent disabled)."],
                }
                await _record_log(exec_id, user_id, "WARN", "RSRCH-02", "Research Agent disabled; skipped LLM call.")
            else:
                async def on_retry(attempt: int, err: str) -> None:
                    nonlocal retries_added
                    retries_added += 1
                    await _record_log(exec_id, user_id, "WARN", "RSRCH-02", f"LLM retry #{attempt}", err)

                resp = await llm_router.complete(
                    LLMRequest(
                        system_prompt=(
                            "You are RSRCH-02, the Corpus Retrieval & Evidence Synthesis agent in RK-NEURAL OS. "
                            "Synthesize an evidence brief grounded strictly in the task objective, plan, retrieved "
                            "memories, and knowledge documents. Never fabricate fake citations. "
                            "Return ONLY a JSON object with keys: "
                            "evidence_summary (str), key_findings (list of str), citations (list of str), "
                            "information_gaps (list of str)."
                        ),
                        user_prompt=(
                            f"Task: {state['title']}\nDescription: {state['description']}\n\n"
                            f"Plan: {json.dumps(state.get('plan') or {}, ensure_ascii=False)}\n\n"
                            f"Retrieved Memories: {json.dumps(context['memories'], ensure_ascii=False)}\n\n"
                            f"Retrieved Documents: {json.dumps(context['documents'], ensure_ascii=False)}"
                        ),
                        provider=state["provider"],
                        model=state["model"],
                        temperature=temp,
                        max_tokens=min(max_tokens, 2500),
                        json_mode=True,
                    ),
                    on_retry=on_retry,
                )
                tokens_added = resp.total_tokens
                try:
                    research = extract_json_object(resp.text)
                except ValueError:
                    research = {
                        "evidence_summary": resp.text.strip(),
                        "key_findings": [],
                        "citations": [d["file_name"] for d in context["documents"]],
                        "information_gaps": [],
                    }
                await _record_log(
                    exec_id, user_id, "INFO", "RSRCH-02",
                    f"Evidence brief synthesized ({len(research.get('key_findings', []))} findings, {resp.total_tokens} tok, {resp.latency_ms}ms)",
                    _safe_json_preview(research),
                )
        finally:
            await _set_agent_status(researcher, "standby")

        await _record_message(
            execution_id=exec_id,
            task_id=task_id,
            user_id=user_id,
            from_agent=researcher,
            to_agent=analyst,
            from_codename="RSRCH-02",
            to_codename="ANLYT-03",
            message_type="handoff",
            stage_name="research",
            content=str(research.get("evidence_summary") or "Evidence brief handed off to Analysis."),
            payload={"research": research},
        )

        return {
            "context": context,
            "research": research,
            "hop_count": hop,
            "retry_count": int(state.get("retry_count") or 0) + retries_added,
            "total_tokens": int(state.get("total_tokens") or 0) + tokens_added,
        }

    async def analysis_node(state: OrchestrationState) -> dict[str, Any]:
        exec_id = UUID(state["execution_id"])
        task_id = UUID(state["task_id"])
        user_id = UUID(state["user_id"])
        await _check_cancel(exec_id)

        agents_by_role, _ = await _load_runtime_bundle(user_id)
        analyst = agents_by_role.get("analysis")
        writer = agents_by_role.get("writer")

        hop = int(state.get("hop_count") or 0) + 1
        max_hops = int(state.get("max_hops") or 8)
        if hop > max_hops:
            raise RuntimeError(f"Execution exceeded max_agent_hops limit ({max_hops})")

        next_state: OrchestrationState = {**state, "hop_count": hop}
        await _sync_progress(exec_id, task_id, "analysis", next_state)
        await _set_agent_status(analyst, "running")

        temp, max_tokens = _agent_params(analyst, 0.15, 2048)
        retries_added = 0
        tokens_added = 0

        try:
            if analyst is not None and not analyst.enabled:
                analysis = {
                    "analysis_summary": "Analysis Agent disabled; forwarding research findings.",
                    "trade_offs": [],
                    "risks": [],
                    "recommendations": list((state.get("research") or {}).get("key_findings") or []),
                }
                await _record_log(exec_id, user_id, "WARN", "ANLYT-03", "Analysis Agent disabled; skipped LLM call.")
            else:
                async def on_retry(attempt: int, err: str) -> None:
                    nonlocal retries_added
                    retries_added += 1
                    await _record_log(exec_id, user_id, "WARN", "ANLYT-03", f"LLM retry #{attempt}", err)

                resp = await llm_router.complete(
                    LLMRequest(
                        system_prompt=(
                            "You are ANLYT-03, the Quantitative & Structural Evaluation agent in RK-NEURAL OS. "
                            "Analyze the task, plan, and evidence brief. Surface trade-offs, operational risks, "
                            "and concrete recommendations. Return ONLY a JSON object with keys: "
                            "analysis_summary (str), trade_offs (list of str), risks (list of str), "
                            "recommendations (list of str)."
                        ),
                        user_prompt=(
                            f"Task: {state['title']}\nDescription: {state['description']}\n\n"
                            f"Plan: {json.dumps(state.get('plan') or {}, ensure_ascii=False)}\n\n"
                            f"Research Brief: {json.dumps(state.get('research') or {}, ensure_ascii=False)}"
                        ),
                        provider=state["provider"],
                        model=state["model"],
                        temperature=temp,
                        max_tokens=min(max_tokens, 2500),
                        json_mode=True,
                    ),
                    on_retry=on_retry,
                )
                tokens_added = resp.total_tokens
                try:
                    analysis = extract_json_object(resp.text)
                except ValueError:
                    analysis = {
                        "analysis_summary": resp.text.strip(),
                        "trade_offs": [],
                        "risks": [],
                        "recommendations": [],
                    }
                await _record_log(
                    exec_id, user_id, "INFO", "ANLYT-03",
                    f"Analytical evaluation complete ({len(analysis.get('risks', []))} risks, {resp.total_tokens} tok, {resp.latency_ms}ms)",
                    _safe_json_preview(analysis),
                )
        finally:
            await _set_agent_status(analyst, "standby")

        await _record_message(
            execution_id=exec_id,
            task_id=task_id,
            user_id=user_id,
            from_agent=analyst,
            to_agent=writer,
            from_codename="ANLYT-03",
            to_codename="SYNTH-04",
            message_type="handoff",
            stage_name="analysis",
            content=str(analysis.get("analysis_summary") or "Analytical evaluation handed off to Writer."),
            payload={"analysis": analysis},
        )

        return {
            "analysis": analysis,
            "hop_count": hop,
            "retry_count": int(state.get("retry_count") or 0) + retries_added,
            "total_tokens": int(state.get("total_tokens") or 0) + tokens_added,
        }

    async def writer_node(state: OrchestrationState) -> dict[str, Any]:
        exec_id = UUID(state["execution_id"])
        task_id = UUID(state["task_id"])
        user_id = UUID(state["user_id"])
        await _check_cancel(exec_id)

        agents_by_role, _ = await _load_runtime_bundle(user_id)
        writer = agents_by_role.get("writer")
        verifier = agents_by_role.get("verification")

        hop = int(state.get("hop_count") or 0) + 1
        max_hops = int(state.get("max_hops") or 8)
        if hop > max_hops:
            raise RuntimeError(f"Execution exceeded max_agent_hops limit ({max_hops})")

        next_state: OrchestrationState = {**state, "hop_count": hop}
        await _sync_progress(exec_id, task_id, "writer", next_state)
        await _set_agent_status(writer, "running")

        temp, max_tokens = _agent_params(writer, 0.35, 3072)
        retries_added = 0
        tokens_added = 0
        prior_critique = (state.get("verification") or {}).get("revision_instructions")

        try:
            if writer is not None and not writer.enabled:
                artifact = {
                    "executive_summary": (state.get("analysis") or {}).get("analysis_summary") or state["title"],
                    "deliverable_markdown": (
                        f"# {state['title']}\n\n"
                        f"{(state.get('analysis') or {}).get('analysis_summary', '')}"
                    ),
                    "action_items": list((state.get("analysis") or {}).get("recommendations") or []),
                }
                await _record_log(exec_id, user_id, "WARN", "SYNTH-04", "Writer Agent disabled; generated minimal summary.")
            else:
                async def on_retry(attempt: int, err: str) -> None:
                    nonlocal retries_added
                    retries_added += 1
                    await _record_log(exec_id, user_id, "WARN", "SYNTH-04", f"LLM retry #{attempt}", err)

                revision_block = (
                    f"\n\nREVISION REQUIRED from VERIF-05:\n{prior_critique}\n"
                    if prior_critique
                    else ""
                )
                resp = await llm_router.complete(
                    LLMRequest(
                        system_prompt=(
                            "You are SYNTH-04, the Technical Specification & Executive Authoring agent in RK-NEURAL OS. "
                            "Synthesize the plan, research brief, and analytical evaluation into a polished final deliverable. "
                            "Return ONLY a JSON object with keys: "
                            "executive_summary (str), deliverable_markdown (str), action_items (list of str)."
                        ),
                        user_prompt=(
                            f"Task: {state['title']}\nDescription: {state['description']}\n\n"
                            f"Plan: {json.dumps(state.get('plan') or {}, ensure_ascii=False)}\n\n"
                            f"Research: {json.dumps(state.get('research') or {}, ensure_ascii=False)}\n\n"
                            f"Analysis: {json.dumps(state.get('analysis') or {}, ensure_ascii=False)}"
                            f"{revision_block}"
                        ),
                        provider=state["provider"],
                        model=state["model"],
                        temperature=temp,
                        max_tokens=min(max_tokens, 3500),
                        json_mode=True,
                    ),
                    on_retry=on_retry,
                )
                tokens_added = resp.total_tokens
                try:
                    artifact = extract_json_object(resp.text)
                except ValueError:
                    artifact = {
                        "executive_summary": resp.text.strip()[:500],
                        "deliverable_markdown": resp.text.strip(),
                        "action_items": [],
                    }
                rev_label = (
                    f"revision #{state.get('revision_count', 0)}"
                    if prior_critique
                    else "initial draft"
                )
                await _record_log(
                    exec_id, user_id, "INFO", "SYNTH-04",
                    f"Deliverable synthesized ({rev_label}, {resp.total_tokens} tok, {resp.latency_ms}ms)",
                    _safe_json_preview(artifact),
                )
        finally:
            await _set_agent_status(writer, "standby")

        await _record_message(
            execution_id=exec_id,
            task_id=task_id,
            user_id=user_id,
            from_agent=writer,
            to_agent=verifier,
            from_codename="SYNTH-04",
            to_codename="VERIF-05",
            message_type="handoff",
            stage_name="writer",
            content=str(artifact.get("executive_summary") or "Draft deliverable submitted for verification."),
            payload={"artifact": artifact},
        )

        return {
            "artifact": artifact,
            "hop_count": hop,
            "retry_count": int(state.get("retry_count") or 0) + retries_added,
            "total_tokens": int(state.get("total_tokens") or 0) + tokens_added,
        }

    async def verification_node(state: OrchestrationState) -> dict[str, Any]:
        exec_id = UUID(state["execution_id"])
        task_id = UUID(state["task_id"])
        user_id = UUID(state["user_id"])
        await _check_cancel(exec_id)

        agents_by_role, _ = await _load_runtime_bundle(user_id)
        verifier = agents_by_role.get("verification")
        writer = agents_by_role.get("writer")

        hop = int(state.get("hop_count") or 0) + 1
        max_hops = int(state.get("max_hops") or 8)
        if hop > max_hops:
            raise RuntimeError(f"Execution exceeded max_agent_hops limit ({max_hops})")

        next_state: OrchestrationState = {**state, "hop_count": hop}
        await _sync_progress(exec_id, task_id, "verification", next_state)
        await _set_agent_status(verifier, "running")

        temp, max_tokens = _agent_params(verifier, 0.0, 2048)
        retries_added = 0
        tokens_added = 0
        rev_count = int(state.get("revision_count") or 0)

        try:
            if verifier is not None and not verifier.enabled:
                verification = {
                    "approved": True,
                    "confidence_score": 0.7,
                    "issues": [],
                    "revision_instructions": "",
                    "proposed_memories": [],
                }
                await _record_log(exec_id, user_id, "WARN", "VERIF-05", "Verification Agent disabled; bypassed audit.")
            else:
                async def on_retry(attempt: int, err: str) -> None:
                    nonlocal retries_added
                    retries_added += 1
                    await _record_log(exec_id, user_id, "WARN", "VERIF-05", f"LLM retry #{attempt}", err)

                resp = await llm_router.complete(
                    LLMRequest(
                        system_prompt=(
                            "You are VERIF-05, the Policy Gate & Factual Integrity Auditor in RK-NEURAL OS. "
                            "Audit the synthesized deliverable against the original objective and plan success criteria. "
                            "Return ONLY a JSON object with keys: "
                            "approved (bool), confidence_score (float 0..1), issues (list of str), "
                            "revision_instructions (str, empty if approved), "
                            "proposed_memories (list of {memory_key, content, importance: 'low'|'medium'|'high'} max 2 durable facts)."
                        ),
                        user_prompt=(
                            f"Objective: {state['title']}\nDescription: {state['description']}\n\n"
                            f"Success Criteria: {json.dumps((state.get('plan') or {}).get('success_criteria', []), ensure_ascii=False)}\n\n"
                            f"Deliverable: {json.dumps(state.get('artifact') or {}, ensure_ascii=False)}\n\n"
                            f"Current revision count: {rev_count}"
                        ),
                        provider=state["provider"],
                        model=state["model"],
                        temperature=temp,
                        max_tokens=min(max_tokens, 2048),
                        json_mode=True,
                    ),
                    on_retry=on_retry,
                )
                tokens_added = resp.total_tokens
                try:
                    verification = extract_json_object(resp.text)
                except ValueError:
                    verification = {
                        "approved": True,
                        "confidence_score": 0.65,
                        "issues": ["Verifier output was non-JSON; treated as soft pass."],
                        "revision_instructions": "",
                        "proposed_memories": [],
                    }
                await _record_log(
                    exec_id, user_id,
                    "INFO" if verification.get("approved") else "WARN",
                    "VERIF-05",
                    f"Verification verdict: approved={verification.get('approved')} confidence={verification.get('confidence_score')} ({resp.total_tokens} tok, {resp.latency_ms}ms)",
                    _safe_json_preview(verification),
                )
        finally:
            await _set_agent_status(verifier, "standby")

        needs_revision = (
            not bool(verification.get("approved"))
            and rev_count < int(state.get("max_revisions") or cfg.max_revisions_per_execution)
            and hop < max_hops
        )
        if needs_revision:
            rev_count += 1
            await _record_message(
                execution_id=exec_id,
                task_id=task_id,
                user_id=user_id,
                from_agent=verifier,
                to_agent=writer,
                from_codename="VERIF-05",
                to_codename="SYNTH-04",
                message_type="critique",
                stage_name="verification",
                content=str(verification.get("revision_instructions") or "Revision requested after audit."),
                payload={"issues": verification.get("issues", []), "revision": rev_count},
            )
        else:
            await _record_message(
                execution_id=exec_id,
                task_id=task_id,
                user_id=user_id,
                from_agent=verifier,
                to_agent=None,
                from_codename="VERIF-05",
                to_codename="OPERATOR",
                message_type="finding",
                stage_name="verification",
                content=(
                    f"Verification complete (approved={verification.get('approved')}, "
                    f"confidence={verification.get('confidence_score')})"
                ),
                payload={"verification": verification},
            )

        return {
            "verification": verification,
            "revision_count": rev_count,
            "route_to_writer": needs_revision,
            "hop_count": hop,
            "retry_count": int(state.get("retry_count") or 0) + retries_added,
            "total_tokens": int(state.get("total_tokens") or 0) + tokens_added,
        }

    async def specialists_node(state: OrchestrationState) -> dict[str, Any]:
        """Run selected Phase 5 specialists (REAS-06, CODE-07, EXEC-08) in parallel safely.

        EXEC-08 operates strictly in sandboxed dry-run planning mode — no shell or OS
        commands are ever executed autonomously.
        """
        exec_id = UUID(state["execution_id"])
        task_id = UUID(state["task_id"])
        user_id = UUID(state["user_id"])
        await _check_cancel(exec_id)

        specialists = list(
            state.get("active_specialists")
            if state.get("active_specialists") is not None
            else select_specialist_agents(state["title"], state["description"])
        )
        if not specialists:
            return {"active_specialists": []}

        agents_by_role, _ = await _load_runtime_bundle(user_id)
        hop = int(state.get("hop_count") or 0)
        max_hops = int(state.get("max_hops") or 8)
        retries_added = 0
        tokens_added = 0
        updates: dict[str, Any] = {"active_specialists": specialists}

        await _sync_progress(exec_id, task_id, "specialists", {**state, "active_specialists": specialists})

        async def _run_single_specialist(role_key: str) -> tuple[str, dict[str, Any], int, int]:
            agent = agents_by_role.get(role_key)
            codename = {
                "reasoning": "REAS-06",
                "coding": "CODE-07",
                "execution": "EXEC-08",
            }[role_key]
            prompts = {
                "reasoning": (
                    "You are REAS-06, the Reasoning Agent in RK-NEURAL OS. Perform multi-step deduction, "
                    "constraint checks, and edge-case discovery. Return ONLY JSON with keys: "
                    "reasoning_summary (str), hypotheses (list of str), edge_cases (list of str)."
                ),
                "coding": (
                    "You are CODE-07, the Coding Agent in RK-NEURAL OS. Produce a safe, typed implementation "
                    "plan and test checklist (no shell execution). Return ONLY JSON with keys: "
                    "design_summary (str), files_to_change (list of str), code_notes (str), test_cases (list of str)."
                ),
                "execution": (
                    "You are EXEC-08, the Sandboxed Execution Planner in RK-NEURAL OS. Produce a DRY-RUN ONLY "
                    "validated action plan (never execute shell or external actions). Return ONLY JSON with keys: "
                    "dry_run_summary (str), steps (list of str), safety_checks (list of str), requires_approval (bool)."
                ),
            }
            if agent is not None and not agent.enabled:
                return role_key, {"skipped": True, "reason": f"{codename} disabled"}, 0, 0
            await _set_agent_status(agent, "running")
            local_retries = 0
            try:
                async def on_retry(attempt: int, err: str) -> None:
                    nonlocal local_retries
                    local_retries += 1
                    await _record_log(exec_id, user_id, "WARN", codename, f"LLM retry #{attempt}", err)

                temp, max_tokens = _agent_params(agent, 0.1, 1536)
                resp = await llm_router.complete(
                    LLMRequest(
                        system_prompt=prompts[role_key],
                        user_prompt=(
                            f"Task: {state['title']}\nDescription: {state['description']}\n\n"
                            f"Plan: {json.dumps(state.get('plan') or {}, ensure_ascii=False)}\n\n"
                            f"Analysis: {json.dumps(state.get('analysis') or {}, ensure_ascii=False)}"
                        ),
                        provider=state["provider"],
                        model=state["model"],
                        temperature=temp,
                        max_tokens=min(max_tokens, 2048),
                        json_mode=True,
                    ),
                    on_retry=on_retry,
                )
                try:
                    parsed = extract_json_object(resp.text)
                except ValueError:
                    parsed = {"summary": resp.text.strip()[:1500]}
                await _record_message(
                    execution_id=exec_id,
                    task_id=task_id,
                    user_id=user_id,
                    from_agent=agent,
                    to_agent=agents_by_role.get("writer"),
                    from_codename=codename,
                    to_codename="SYNTH-04",
                    message_type="specialist_finding",
                    stage_name="specialists",
                    content=str(
                        parsed.get("reasoning_summary")
                        or parsed.get("design_summary")
                        or parsed.get("dry_run_summary")
                        or f"{codename} completed specialist pass."
                    ),
                    payload=parsed,
                )
                await _record_log(
                    exec_id, user_id, "INFO", codename,
                    f"Specialist complete ({resp.total_tokens} tok, {resp.latency_ms}ms)",
                    _safe_json_preview(parsed),
                )
                return role_key, parsed, resp.total_tokens, local_retries
            finally:
                await _set_agent_status(agent, "standby")

        # Keep within hop budget
        available_hops = max(0, max_hops - hop)
        to_run = specialists[:available_hops] if available_hops > 0 else []
        if to_run:
            results = await asyncio.gather(*(_run_single_specialist(r) for r in to_run))
            for role_key, parsed, toks, rts in results:
                hop += 1
                tokens_added += toks
                retries_added += rts
                if role_key == "reasoning":
                    updates["reasoning"] = parsed
                elif role_key == "coding":
                    updates["coding"] = parsed
                elif role_key == "execution":
                    updates["execution_plan"] = parsed

        updates["hop_count"] = hop
        updates["retry_count"] = int(state.get("retry_count") or 0) + retries_added
        updates["total_tokens"] = int(state.get("total_tokens") or 0) + tokens_added
        return updates

    def _after_verification(
        state: OrchestrationState,
    ) -> Literal["writer_step", "release_approval_gate_step"]:
        if state.get("route_to_writer"):
            return "writer_step"
        return "release_approval_gate_step"

    async def release_approval_gate_node(state: OrchestrationState) -> dict[str, Any]:
        exec_id = UUID(state["execution_id"])
        task_id = UUID(state["task_id"])
        user_id = UUID(state["user_id"])
        await _check_cancel(exec_id)

        approved_gates = list(state.get("approved_gates") or [])
        must_gate = bool(state.get("require_verification_gate")) or not bool(
            (state.get("verification") or {}).get("approved")
        )
        if not must_gate or "verification_release_gate" in approved_gates:
            return {"paused_for_approval": False}

        agents_by_role, _ = await _load_runtime_bundle(user_id)
        verifier = agents_by_role.get("verification")
        ver = state.get("verification") or {}
        summary = (
            "Verification flagged issues requiring operator review prior to release."
            if not ver.get("approved")
            else "Final release gate enabled — approve to publish output and persist extracted memories."
        )

        updated_state: OrchestrationState = {**state, "resume_from": "finalize"}
        cp = await _create_checkpoint(
            execution_id=exec_id,
            task_id=task_id,
            user_id=user_id,
            checkpoint_key="verification_release_gate",
            stage_name="verification",
            action_type="final_release",
            title=f"Approve final output for '{state['title'][:120]}'",
            summary=summary,
            proposed_payload={
                "verification": ver,
                "executive_summary": (state.get("artifact") or {}).get("executive_summary"),
                "proposed_memories": ver.get("proposed_memories", []),
            },
        )
        updated_state["active_checkpoint_id"] = str(cp.id)
        await _record_log(
            exec_id, user_id, "WARN", "orchestrator.gate",
            "Execution paused at final release verification gate awaiting operator decision.",
            summary,
        )
        await _record_message(
            execution_id=exec_id,
            task_id=task_id,
            user_id=user_id,
            from_agent=verifier,
            to_agent=None,
            from_codename="VERIF-05",
            to_codename="OPERATOR",
            message_type="approval_request",
            stage_name="release_approval_gate",
            content=summary,
            payload={"checkpoint_id": str(cp.id)},
        )
        await _sync_progress(
            exec_id, task_id, "release_approval_gate", updated_state,
            status="awaiting_approval", task_status="running",
        )
        return {
            "paused_for_approval": True,
            "active_checkpoint_id": str(cp.id),
            "resume_from": "finalize",
        }

    def _after_release_gate(
        state: OrchestrationState,
    ) -> Literal["finalize_step", "__end__"]:
        return "__end__" if state.get("paused_for_approval") else "finalize_step"

    async def finalize_node(state: OrchestrationState) -> dict[str, Any]:
        exec_id = UUID(state["execution_id"])
        task_id = UUID(state["task_id"])
        user_id = UUID(state["user_id"])
        await _check_cancel(exec_id)

        agents_by_role, _ = await _load_runtime_bundle(user_id)
        verifier = agents_by_role.get("verification")
        can_write_mem = _agent_tool_enabled(verifier, "memory_center", True)

        persisted_memory_ids: list[str] = list(state.get("persisted_memory_ids") or [])
        proposed = (state.get("verification") or {}).get("proposed_memories") or []

        factory = get_session_factory()
        async with factory() as session:
            if can_write_mem and isinstance(proposed, list):
                for item in proposed[:2]:
                    if not isinstance(item, dict):
                        continue
                    key = str(item.get("memory_key") or "").strip()[:160]
                    content = str(item.get("content") or "").strip()
                    imp = str(item.get("importance") or "medium").lower()
                    if imp not in {"low", "medium", "high"}:
                        imp = "medium"
                    if not key or not content:
                        continue
                    mem = MemoryEntry(
                        user_id=user_id,
                        tier="long_term",
                        memory_key=key,
                        content=content,
                        source=f"Agent VERIF-05 · Exec {str(exec_id)[:8]}",
                        importance=imp,
                        pinned=False,
                        ttl_label="Persistent",
                    )
                    session.add(mem)
                    await session.flush()
                    persisted_memory_ids.append(str(mem.id))

            exec_summary = str(
                (state.get("artifact") or {}).get("executive_summary")
                or (state.get("analysis") or {}).get("analysis_summary")
                or f"Completed execution for '{state['title']}'"
            )
            final_output = {
                "plan": state.get("plan"),
                "context": state.get("context"),
                "research": state.get("research"),
                "analysis": state.get("analysis"),
                "reasoning": state.get("reasoning"),
                "coding": state.get("coding"),
                "execution_plan": state.get("execution_plan"),
                "active_specialists": list(state.get("active_specialists") or []),
                "artifact": state.get("artifact"),
                "verification": state.get("verification"),
                "persisted_memory_ids": persisted_memory_ids,
                "metrics": {
                    "provider": state.get("provider"),
                    "model": state.get("model"),
                    "hop_count": int(state.get("hop_count") or 0),
                    "retry_count": int(state.get("retry_count") or 0),
                    "revision_count": int(state.get("revision_count") or 0),
                    "total_tokens": int(state.get("total_tokens") or 0),
                },
            }

            execution = await session.get(TaskExecution, exec_id)
            now = datetime.now(timezone.utc)
            duration_ms = None
            if execution is not None:
                execution.status = "completed"
                execution.stage_name = STAGE_ORDER_MAP["finalize"][1][:120]
                execution.current_node = "finalize"
                execution.completed_at = now
                if execution.started_at is not None:
                    duration_ms = int((now - execution.started_at).total_seconds() * 1000)
                execution.duration_ms = duration_ms
                execution.hop_count = int(state.get("hop_count") or 0)
                execution.retry_count = int(state.get("retry_count") or 0)
                execution.total_tokens = int(state.get("total_tokens") or 0)
                execution.output_payload = final_output

            task = await session.get(Task, task_id)
            if task is not None:
                task.status = "completed"
                task.progress = 100
                task.stage_summary = STAGE_ORDER_MAP["finalize"][1][:255]
                task.result_summary = exec_summary
                task.final_output = final_output

            await session.commit()

        await _record_log(
            exec_id, user_id, "INFO", "orchestrator",
            f"Execution completed ({state.get('hop_count', 0)} hops, {state.get('total_tokens', 0)} tokens, {len(persisted_memory_ids)} memories persisted)",
        )
        await event_bus.publish(
            exec_id,
            "completed",
            {
                "execution_id": str(exec_id),
                "task_id": str(task_id),
                "status": "completed",
                "progress": 100,
                "result_summary": exec_summary,
                "persisted_memory_ids": persisted_memory_ids,
                "total_tokens": int(state.get("total_tokens") or 0),
                "duration_ms": duration_ms,
            },
        )
        return {
            "persisted_memory_ids": persisted_memory_ids,
            "result_summary": exec_summary,
            "paused_for_approval": False,
        }

    # Build LangGraph StateGraph with collision-free *_step node names
    graph = StateGraph(OrchestrationState)
    graph.add_node("planner_step", planner_node)
    graph.add_node("plan_approval_gate_step", plan_approval_gate_node)
    graph.add_node("research_step", research_node)
    graph.add_node("analysis_step", analysis_node)
    graph.add_node("specialists_step", specialists_node)
    graph.add_node("writer_step", writer_node)
    graph.add_node("verification_step", verification_node)
    graph.add_node("release_approval_gate_step", release_approval_gate_node)
    graph.add_node("finalize_step", finalize_node)

    graph.set_conditional_entry_point(
        _entry_router,
        {
            "planner_step": "planner_step",
            "research_step": "research_step",
            "analysis_step": "analysis_step",
            "specialists_step": "specialists_step",
            "writer_step": "writer_step",
            "verification_step": "verification_step",
            "finalize_step": "finalize_step",
        },
    )
    graph.add_edge("planner_step", "plan_approval_gate_step")
    graph.add_conditional_edges(
        "plan_approval_gate_step",
        _after_plan_gate,
        {"research_step": "research_step", "__end__": END},
    )
    graph.add_edge("research_step", "analysis_step")
    graph.add_edge("analysis_step", "specialists_step")
    graph.add_edge("specialists_step", "writer_step")
    graph.add_edge("writer_step", "verification_step")
    graph.add_conditional_edges(
        "verification_step",
        _after_verification,
        {
            "writer_step": "writer_step",
            "release_approval_gate_step": "release_approval_gate_step",
        },
    )
    graph.add_conditional_edges(
        "release_approval_gate_step",
        _after_release_gate,
        {"finalize_step": "finalize_step", "__end__": END},
    )
    graph.add_edge("finalize_step", END)

    return graph.compile()
