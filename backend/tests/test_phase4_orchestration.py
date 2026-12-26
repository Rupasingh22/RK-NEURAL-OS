"""Comprehensive tests for Phase 4 LLM routing, LangGraph orchestration, and APIs."""

from __future__ import annotations

import json
from uuid import UUID

import httpx
from httpx import AsyncClient
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.engine.context import retrieve_relevant_context
from app.engine.llm import (
    LLMRequest,
    LLMRouter,
    extract_json_object,
    list_provider_descriptors,
    resolve_provider_and_model,
)
from app.engine.runner import run_orchestration_state
from app.models.agent import Agent
from app.models.document import Document
from app.models.execution import ExecutionLog, TaskExecution
from app.models.memory import MemoryEntry
from app.models.orchestration import AgentMessage, ApprovalCheckpoint
from app.models.task import Task
from app.core.exceptions import ServiceUnavailableError
from tests.conftest import register_and_login


def _make_settings(**overrides) -> Settings:
    base = dict(
        database_url="postgresql+asyncpg://u:p@127.0.0.1:5432/db",
        jwt_secret_key="a" * 32,
        llm_retry_backoff_seconds=0.1,
        llm_max_retries=2,
        openai_api_key=None,
        anthropic_api_key=None,
        gemini_api_key=None,
        ollama_base_url=None,
        openai_compatible_base_url=None,
        default_llm_provider=None,
        default_llm_model=None,
    )
    base.update(overrides)
    return Settings(**base)


def _mock_json_router(handler_fn) -> LLMRouter:
    settings = _make_settings(
        openai_api_key="sk-test-secret-do-not-leak",
        default_llm_provider="openai",
        openai_default_model="gpt-4o-mini",
    )
    transport = httpx.MockTransport(handler_fn)
    return LLMRouter(settings=settings, transport=transport)


def test_extract_json_object_variants() -> None:
    assert extract_json_object('{"a": 1}') == {"a": 1}
    assert extract_json_object('```json\n{"b": "ok"}\n```') == {"b": "ok"}
    assert extract_json_object('Here is the result:\n{"c": true}\nThanks!') == {"c": True}
    with pytest.raises(ValueError):
        extract_json_object("")
    with pytest.raises(ValueError):
        extract_json_object("plain non-json text")


def test_provider_resolution_fails_closed_without_keys() -> None:
    cfg = _make_settings()
    descriptors = list_provider_descriptors(cfg)
    assert all(not d.configured for d in descriptors)
    with pytest.raises(ServiceUnavailableError) as exc_info:
        resolve_provider_and_model(settings=cfg)
    assert exc_info.value.code == "llm_not_configured"


async def test_llm_router_adapters_and_retry_backoff() -> None:
    attempts = {"openai": 0}

    def openai_handler(request: httpx.Request) -> httpx.Response:
        attempts["openai"] += 1
        if attempts["openai"] == 1:
            return httpx.Response(429, text="rate limited")
        assert request.headers["Authorization"] == "Bearer sk-test-key"
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [{"message": {"content": '{"status":"ok"}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    retries_seen: list[int] = []

    async def on_retry(attempt: int, _err: str) -> None:
        retries_seen.append(attempt)

    cfg = _make_settings(openai_api_key="sk-test-key")
    resp = await LLMRouter(cfg, httpx.MockTransport(openai_handler)).complete(
        LLMRequest(system_prompt="sys", user_prompt="usr", provider="openai", model="gpt-4o-mini", json_mode=True),
        on_retry=on_retry,
    )
    assert resp.text == '{"status":"ok"}'
    assert resp.total_tokens == 15
    assert resp.retries_used == 1
    assert retries_seen == [1]

    # Anthropic wire format
    def anth_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-api-key"] == "sk-ant-test"
        return httpx.Response(
            200,
            json={
                "model": "claude-3-5-sonnet-latest",
                "content": [{"type": "text", "text": "hello from claude"}],
                "usage": {"input_tokens": 12, "output_tokens": 6},
            },
        )

    resp_a = await LLMRouter(_make_settings(anthropic_api_key="sk-ant-test"), httpx.MockTransport(anth_handler)).complete(
        LLMRequest(system_prompt="sys", user_prompt="usr", provider="anthropic", model="claude-3-5-sonnet-latest")
    )
    assert resp_a.text == "hello from claude"
    assert resp_a.total_tokens == 18

    # Gemini wire format
    def gem_handler(request: httpx.Request) -> httpx.Response:
        assert "key=gem-key" in str(request.url)
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "hello from gemini"}]}}],
                "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 4, "totalTokenCount": 12},
            },
        )

    resp_g = await LLMRouter(_make_settings(gemini_api_key="gem-key"), httpx.MockTransport(gem_handler)).complete(
        LLMRequest(system_prompt="sys", user_prompt="usr", provider="gemini", model="gemini-2.0-flash", json_mode=True)
    )
    assert resp_g.text == "hello from gemini"
    assert resp_g.total_tokens == 12

    # Ollama wire format
    def ol_handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url).endswith("/api/chat")
        return httpx.Response(
            200,
            json={
                "model": "llama3.1:8b",
                "message": {"content": "hello from ollama"},
                "prompt_eval_count": 9,
                "eval_count": 7,
            },
        )

    resp_o = await LLMRouter(_make_settings(ollama_base_url="http://127.0.0.1:11434"), httpx.MockTransport(ol_handler)).complete(
        LLMRequest(system_prompt="sys", user_prompt="usr", provider="ollama", model="llama3.1:8b")
    )
    assert resp_o.text == "hello from ollama"
    assert resp_o.total_tokens == 16


async def test_llm_providers_endpoint_and_unconfigured_execute_503(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = await register_and_login(client, "p4-ops@rk-neural.dev")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}

    monkeypatch.setattr("app.api.v1.endpoints.llm.get_settings", lambda: _make_settings())
    monkeypatch.setattr("app.services.orchestration_service.get_settings", lambda: _make_settings())

    res = await client.get("/api/v1/llm/providers", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["ready"] is False
    assert body["active_provider"] is None
    assert len(body["providers"]) == 5
    # Verify no secret values or raw key fields exist (requires_api_key bool is safe metadata)
    for provider in body["providers"]:
        assert "api_key" not in provider
        assert "secret" not in provider

    task_res = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Test Unconfigured Execute", "description": "Should fail honestly with 503.", "priority": "normal"},
    )
    assert task_res.status_code == 201
    task_id = task_res.json()["id"]

    exec_res = await client.post(f"/api/v1/tasks/{task_id}/execute", headers=headers, json={})
    assert exec_res.status_code == 503
    assert exec_res.json()["code"] == "llm_not_configured"


async def test_context_retrieval_ranks_and_isolates_user(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    a = await register_and_login(client, "ctx-a@rk-neural.dev")
    b = await register_and_login(client, "ctx-b@rk-neural.dev")
    uid_a = UUID(a["user"]["id"])
    uid_b = UUID(b["user"]["id"])

    db_session.add_all(
        [
            MemoryEntry(
                user_id=uid_a,
                tier="long_term",
                memory_key="checkpoint.postgres_ttl",
                content="Use PostgreSQL JSONB for checkpoint state persistence.",
                importance="high",
                pinned=True,
                source="Operator",
                ttl_label="Persistent",
            ),
            MemoryEntry(
                user_id=uid_a,
                tier="short_term",
                memory_key="unrelated.lunch",
                content="Order coffee beans tomorrow.",
                importance="low",
                pinned=False,
                source="Operator",
                ttl_label="2h",
            ),
            MemoryEntry(
                user_id=uid_b,
                tier="long_term",
                memory_key="secret.other_user",
                content="PostgreSQL checkpoint secret belonging to user B.",
                importance="high",
                pinned=True,
                source="Operator",
                ttl_label="Persistent",
            ),
            Document(
                user_id=uid_a,
                title="PostgreSQL Checkpoint Architecture",
                file_name="pg-checkpoints.md",
                category="Architecture",
                mime_type="text/markdown",
                size_bytes=512,
                indexed_chunks=1,
                summary="Details JSONB checkpoint persistence.",
                tags=["postgresql", "checkpoints"],
            ),
        ]
    )
    await db_session.commit()

    ctx = await retrieve_relevant_context(
        db_session, uid_a, "Audit PostgreSQL checkpoint state persistence"
    )
    assert len(ctx["memories"]) == 2
    assert ctx["memories"][0]["memory_key"] == "checkpoint.postgres_ttl"
    assert all("other_user" not in m["memory_key"] for m in ctx["memories"])
    assert len(ctx["documents"]) == 1
    assert ctx["documents"][0]["file_name"] == "pg-checkpoints.md"


async def test_langgraph_full_pipeline_revision_loop_and_memory_persistence(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    session = await register_and_login(client, "lg-full@rk-neural.dev")
    user_id = UUID(session["user"]["id"])

    # Create task & execution record
    task = Task(
        user_id=user_id,
        title="Evaluate Checkpoint Persistence",
        description="Analyze PostgreSQL JSONB checkpointing for multi-agent execution.",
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

    verif_calls = {"count": 0}

    def multi_agent_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        sys_prompt = body["messages"][0]["content"]
        if "PLAN-01" in sys_prompt:
            content = {
                "objective_summary": "Evaluate PG checkpointing",
                "subtasks": [{"id": "S1", "owner": "RSRCH-02", "action": "Gather evidence"}],
                "success_criteria": ["Covers durability and latency"],
                "risk_level": "low",
                "requires_human_approval": False,
                "approval_reason": "",
            }
        elif "RSRCH-02" in sys_prompt:
            content = {
                "evidence_summary": "JSONB checkpoints offer atomic ACID durability.",
                "key_findings": ["ACID rollback support", "Simple indexing"],
                "citations": [],
                "information_gaps": [],
            }
        elif "ANLYT-03" in sys_prompt:
            content = {
                "analysis_summary": "Low operational overhead for <1MB state blobs.",
                "trade_offs": ["Write amplification on frequent updates"],
                "risks": ["Unbounded growth without retention"],
                "recommendations": ["Add retention policy"],
            }
        elif "SYNTH-04" in sys_prompt:
            is_rev = "REVISION REQUIRED" in body["messages"][1]["content"]
            content = {
                "executive_summary": (
                    "Revised: Recommend PostgreSQL JSONB checkpoints with 30-day retention."
                    if is_rev
                    else "Initial draft: Use PostgreSQL checkpoints."
                ),
                "deliverable_markdown": "# Report\nRevised content." if is_rev else "# Draft",
                "action_items": ["Enforce 30-day retention policy"],
            }
        else:  # VERIF-05
            verif_calls["count"] += 1
            if verif_calls["count"] == 1:
                content = {
                    "approved": False,
                    "confidence_score": 0.55,
                    "issues": ["Missing retention recommendation"],
                    "revision_instructions": "Add explicit 30-day retention recommendation.",
                    "proposed_memories": [],
                }
            else:
                content = {
                    "approved": True,
                    "confidence_score": 0.94,
                    "issues": [],
                    "revision_instructions": "",
                    "proposed_memories": [
                        {
                            "memory_key": "architecture.checkpoint_policy",
                            "content": "PostgreSQL JSONB checkpoints use a 30-day retention policy.",
                            "importance": "high",
                        }
                    ],
                }
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [{"message": {"content": json.dumps(content)}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35},
            },
        )

    router = _mock_json_router(multi_agent_handler)
    cfg = _make_settings(openai_api_key="sk-test", max_revisions_per_execution=2)

    await run_orchestration_state(
        {
            "execution_id": str(execution.id),
            "task_id": str(task.id),
            "user_id": str(user_id),
            "title": task.title,
            "description": task.description,
            "priority": task.priority,
            "provider": "openai",
            "model": "gpt-4o-mini",
            "max_hops": 10,
            "max_revisions": 2,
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

    task_id = task.id
    exec_id = execution.id
    db_session.expire_all()
    db_task = await db_session.get(Task, task_id)
    db_exec = await db_session.get(TaskExecution, exec_id)
    assert db_task is not None and db_exec is not None
    assert db_task.status == "completed"
    assert db_task.progress == 100
    assert db_task.result_summary is not None and "Revised" in db_task.result_summary
    assert db_exec.status == "completed"
    assert db_exec.total_tokens == 35 * 7  # PLAN + RSRCH + ANLYT + SYNTH + VERIF(fail) + SYNTH(rev) + VERIF(pass)
    assert db_exec.hop_count == 7
    assert verif_calls["count"] == 2

    # Verify agent-to-agent messages persisted including critique loop
    msgs = list(
        (await db_session.execute(select(AgentMessage).where(AgentMessage.execution_id == exec_id)))
        .scalars()
        .all()
    )
    msg_types = [m.message_type for m in msgs]
    assert "delegation" in msg_types
    assert "handoff" in msg_types
    assert "critique" in msg_types
    assert "finding" in msg_types

    # Verify memory persisted by VERIF-05
    mems = list(
        (await db_session.execute(select(MemoryEntry).where(MemoryEntry.user_id == user_id)))
        .scalars()
        .all()
    )
    assert any(m.memory_key == "architecture.checkpoint_policy" for m in mems)

    # Verify all agents returned to standby
    agents = list((await db_session.execute(select(Agent).where(Agent.user_id == user_id))).scalars().all())
    assert all(a.status == "standby" for a in agents)


async def test_human_approval_checkpoint_pause_reject_and_user_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user_a = await register_and_login(client, "gate-a@rk-neural.dev")
    user_b = await register_and_login(client, "gate-b@rk-neural.dev")
    uid_a = UUID(user_a["user"]["id"])
    headers_a = {"Authorization": f"Bearer {user_a['tokens']['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['tokens']['access_token']}"}

    task = Task(
        user_id=uid_a,
        title="Production deploy database migration",
        description="Execute sensitive production deploy with external webhook notification.",
        priority="critical",
        status="running",
        progress=5,
        stage_summary="Initializing",
    )
    db_session.add(task)
    await db_session.flush()
    execution = TaskExecution(
        task_id=task.id,
        user_id=uid_a,
        status="running",
        stage_name="Initializing",
        provider="openai",
        model="gpt-4o-mini",
    )
    db_session.add(execution)
    await db_session.commit()

    def planner_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "objective_summary": "Sensitive deploy",
                                    "subtasks": [{"id": "S1", "owner": "RSRCH-02", "action": "Check impact"}],
                                    "success_criteria": ["Operator approved"],
                                    "risk_level": "high",
                                    "requires_human_approval": True,
                                    "approval_reason": "Sensitive production action requires approval.",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
            },
        )

    await run_orchestration_state(
        {
            "execution_id": str(execution.id),
            "task_id": str(task.id),
            "user_id": str(uid_a),
            "title": task.title,
            "description": task.description,
            "priority": task.priority,
            "provider": "openai",
            "model": "gpt-4o-mini",
            "max_hops": 8,
            "max_revisions": 1,
            "require_verification_gate": True,
            "strict_schema_validation": True,
            "hop_count": 0,
            "retry_count": 0,
            "revision_count": 0,
            "total_tokens": 0,
            "approved_gates": [],
        },
        llm_router=_mock_json_router(planner_handler),
        settings=_make_settings(openai_api_key="sk-test"),
    )

    # Confirm execution paused at human approval gate
    cp_res = await client.get(f"/api/v1/executions/{execution.id}/checkpoints", headers=headers_a)
    assert cp_res.status_code == 200
    cps = cp_res.json()["items"]
    assert len(cps) == 1
    assert cps[0]["status"] == "pending"
    assert cps[0]["checkpoint_key"] == "high_risk_plan_gate"
    cp_id = cps[0]["id"]

    # User B must NOT access User A's messages, checkpoints, cancel, or decide
    assert (await client.get(f"/api/v1/executions/{execution.id}/checkpoints", headers=headers_b)).status_code == 404
    assert (await client.get(f"/api/v1/executions/{execution.id}/messages", headers=headers_b)).status_code == 404
    assert (await client.post(f"/api/v1/executions/{execution.id}/cancel", headers=headers_b)).status_code == 404
    assert (
        await client.post(
            f"/api/v1/executions/{execution.id}/checkpoints/{cp_id}/decide",
            headers=headers_b,
            json={"decision": "approve"},
        )
    ).status_code == 404

    # User A rejects checkpoint -> cleanly cancels execution & task
    dec_res = await client.post(
        f"/api/v1/executions/{execution.id}/checkpoints/{cp_id}/decide",
        headers=headers_a,
        json={"decision": "reject", "note": "Hold until maintenance window."},
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["status"] == "rejected"

    exec_after = await client.get(f"/api/v1/executions/{execution.id}", headers=headers_a)
    assert exec_after.json()["status"] == "cancelled"
    task_after = await client.get(f"/api/v1/tasks/{task.id}", headers=headers_a)
    assert task_after.json()["status"] == "cancelled"

    # Double decision must return 409 Conflict
    dup_res = await client.post(
        f"/api/v1/executions/{execution.id}/checkpoints/{cp_id}/decide",
        headers=headers_a,
        json={"decision": "approve"},
    )
    assert dup_res.status_code == 409

    # Global checkpoints endpoint returns decided checkpoint for A, empty for B
    all_a = await client.get("/api/v1/checkpoints", headers=headers_a)
    all_b = await client.get("/api/v1/checkpoints", headers=headers_b)
    assert all_a.json()["total"] == 1
    assert all_b.json()["total"] == 0


async def test_max_agent_hops_limit_fails_cleanly(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    session = await register_and_login(client, "hops@rk-neural.dev")
    user_id = UUID(session["user"]["id"])

    task = Task(
        user_id=user_id,
        title="Hops limit check",
        description="Should fail when max_hops=1 stops stage 2.",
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

    def ok_plan(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "objective_summary": "x",
                                    "subtasks": [],
                                    "success_criteria": [],
                                    "risk_level": "low",
                                    "requires_human_approval": False,
                                    "approval_reason": "",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
            },
        )

    await run_orchestration_state(
        {
            "execution_id": str(execution.id),
            "task_id": str(task.id),
            "user_id": str(user_id),
            "title": task.title,
            "description": task.description,
            "priority": task.priority,
            "provider": "openai",
            "model": "gpt-4o-mini",
            "max_hops": 1,
            "max_revisions": 0,
            "require_verification_gate": False,
            "strict_schema_validation": True,
            "hop_count": 0,
            "retry_count": 0,
            "revision_count": 0,
            "total_tokens": 0,
            "approved_gates": [],
        },
        llm_router=_mock_json_router(ok_plan),
        settings=_make_settings(openai_api_key="sk-test"),
    )

    exec_id = execution.id
    db_session.expire_all()
    db_exec = await db_session.get(TaskExecution, exec_id)
    assert db_exec is not None
    assert db_exec.status == "failed"
    assert db_exec.error_message is not None and "max_agent_hops" in db_exec.error_message
