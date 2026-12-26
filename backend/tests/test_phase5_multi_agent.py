"""Phase 5 multi-agent intelligence & orchestration unit/integration tests."""

from __future__ import annotations

import json
from uuid import UUID

import httpx
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.engine.graph import select_specialist_agents
from app.engine.llm import LLMRouter
from app.engine.runner import run_orchestration_state
from app.models.agent import Agent
from app.models.execution import TaskExecution
from app.models.orchestration import AgentMessage
from app.models.task import Task
from tests.conftest import register_and_login


def _make_settings(**overrides) -> Settings:
    base = dict(
        database_url="postgresql+asyncpg://u:p@127.0.0.1:5432/db",
        jwt_secret_key="a" * 32,
        llm_retry_backoff_seconds=0.1,
        llm_max_retries=1,
        openai_api_key="sk-test-phase5",
        default_llm_provider="openai",
        openai_default_model="gpt-4o-mini",
    )
    base.update(overrides)
    return Settings(**base)


def test_dynamic_specialist_routing_selection() -> None:
    assert "coding" in select_specialist_agents("Implement Python API endpoint", "Write unit tests")
    assert "reasoning" in select_specialist_agents("Prove logic edge cases", "Evaluate hypothesis")
    assert "execution" in select_specialist_agents("Dry-run rollout checklist", "Plan migration step")
    assert select_specialist_agents("Write Q4 summary", "Brief executives on metrics") == []


async def test_phase5_all_specialists_provisioned_and_parallel_execution(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    session = await register_and_login(client, "p5-parallel@example.com")
    user_id = UUID(session["user"]["id"])
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}

    agents_resp = await client.get("/api/v1/agents", headers=headers)
    assert agents_resp.status_code == 200
    roles = {a["role_key"] for a in agents_resp.json()["items"]}
    expected_roles = {
        "coordinator",
        "planner",
        "research",
        "analysis",
        "reasoning",
        "coding",
        "execution",
        "writer",
        "verification",
        "memory",
    }
    assert expected_roles.issubset(roles)

    # Task that triggers all 3 parallel specialists: coding + reasoning + execution
    task = Task(
        user_id=user_id,
        title="Implement API endpoint dry-run and prove edge cases",
        description="Write Python code, check logic edge cases, and build a dry-run rollout checklist.",
        priority="normal",
        status="running",
        progress=5,
        stage_summary="Initializing",
    )
    db_session.add(task)
    await db_session.flush()
    execution = TaskExecution(
        task_id=task.id,
        user_id=user_id,
        status="running",
        stage_name="Initializing",
        provider="openai",
        model="gpt-4o-mini",
    )
    db_session.add(execution)
    await db_session.commit()
    task_id = task.id
    exec_id = execution.id

    def specialist_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        sys_prompt = body["messages"][0]["content"]
        if "PLAN-01" in sys_prompt:
            content = {
                "objective_summary": "Parallel specialist run",
                "subtasks": [{"id": "S1", "owner": "CODE-07", "action": "Design endpoint"}],
                "success_criteria": ["All specialists complete safely"],
                "risk_level": "low",
                "requires_human_approval": False,
                "approval_reason": "",
            }
        elif "REAS-06" in sys_prompt:
            content = {
                "reasoning_summary": "Logic verified with zero contradictions.",
                "hypotheses": ["H1 valid"],
                "edge_cases": ["Empty payload"],
            }
        elif "CODE-07" in sys_prompt:
            content = {
                "design_summary": "Clean typed FastAPI endpoint design.",
                "files_to_change": ["app/api/v1/endpoints/example.py"],
                "code_notes": "Use Pydantic validation",
                "test_cases": ["test_empty_payload"],
            }
        elif "EXEC-08" in sys_prompt:
            content = {
                "dry_run_summary": "Dry-run validated; no shell commands executed.",
                "steps": ["Validate schema", "Review diff"],
                "safety_checks": ["No external side effects"],
                "requires_approval": False,
            }
        elif "SYNTH-04" in sys_prompt:
            content = {
                "executive_summary": "Integrated output from all parallel specialists.",
                "deliverable_markdown": "# Complete Deliverable",
                "action_items": ["Review and merge"],
            }
        elif "VERIF-05" in sys_prompt:
            content = {
                "approved": True,
                "confidence_score": 0.96,
                "issues": [],
                "revision_instructions": "",
                "proposed_memories": [],
            }
        else:
            content = {
                "evidence_summary": "Context synthesized.",
                "analysis_summary": "Trade-offs clear.",
                "key_findings": ["F1"],
                "citations": [],
                "information_gaps": [],
                "trade_offs": [],
                "risks": [],
                "recommendations": ["Proceed"],
            }
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [{"message": {"content": json.dumps(content)}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
            },
        )

    cfg = _make_settings()
    router = LLMRouter(settings=cfg, transport=httpx.MockTransport(specialist_handler))
    await run_orchestration_state(
        {
            "execution_id": str(exec_id),
            "task_id": str(task_id),
            "user_id": str(user_id),
            "title": task.title,
            "description": task.description,
            "priority": task.priority,
            "provider": "openai",
            "model": "gpt-4o-mini",
            "max_hops": 12,
            "max_revisions": 1,
            "require_verification_gate": False,
            "strict_schema_validation": True,
            "hop_count": 0,
            "retry_count": 0,
            "revision_count": 0,
            "total_tokens": 0,
            "approved_gates": [],
        },
        llm_router=router,
        settings=cfg,
    )

    db_session.expire_all()
    db_exec = await db_session.get(TaskExecution, exec_id)
    assert db_exec is not None
    assert db_exec.status == "completed"
    # 5 core stages + 3 parallel specialists = 8 hops
    assert db_exec.hop_count == 8
    payload = db_exec.output_payload or {}
    assert payload.get("reasoning", {}).get("reasoning_summary")
    assert payload.get("coding", {}).get("design_summary")
    assert payload.get("execution_plan", {}).get("dry_run_summary")

    msgs = list(
        (await db_session.execute(select(AgentMessage).where(AgentMessage.execution_id == exec_id)))
        .scalars()
        .all()
    )
    senders = {m.from_codename for m in msgs}
    assert {"PLAN-01", "RSRCH-02", "ANLYT-03", "REAS-06", "CODE-07", "EXEC-08", "SYNTH-04", "VERIF-05"}.issubset(senders)

    agents = list((await db_session.execute(select(Agent).where(Agent.user_id == user_id))).scalars().all())
    assert all(a.status == "standby" for a in agents)
