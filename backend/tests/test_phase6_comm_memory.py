"""Phase 6 tests: idempotent agent messaging, versioned scoped memory, token-budgeted search, and isolation."""

from __future__ import annotations

from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.graph import _record_message
from app.models.execution import TaskExecution
from app.models.orchestration import AgentMessage
from app.models.task import Task
from tests.conftest import register_and_login


async def test_memory_versioned_upsert_conflict_and_isolation(client: AsyncClient) -> None:
    a = await register_and_login(client, "p6-mem-a@example.com")
    b = await register_and_login(client, "p6-mem-b@example.com")
    ha = {"Authorization": f"Bearer {a['tokens']['access_token']}"}
    hb = {"Authorization": f"Bearer {b['tokens']['access_token']}"}

    # Initial upsert creates v1
    r1 = await client.post(
        "/api/v1/memory/upsert",
        headers=ha,
        json={
            "tier": "long_term",
            "scope": "shared",
            "memory_key": "architecture.retry_policy",
            "content": "Use exponential backoff with 2 retries.",
            "importance": "high",
            "pinned": True,
        },
    )
    assert r1.status_code == 200
    m1 = r1.json()
    assert m1["version"] == 1
    assert m1["scope"] == "shared"

    # Second upsert with matching expected_version increments to v2
    r2 = await client.post(
        "/api/v1/memory/upsert",
        headers=ha,
        json={
            "tier": "long_term",
            "scope": "shared",
            "memory_key": "architecture.retry_policy",
            "content": "Use exponential backoff with 3 retries and jitter.",
            "importance": "high",
            "pinned": True,
            "expected_version": 1,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["id"] == m1["id"]
    assert r2.json()["version"] == 2

    # Stale expected_version returns 409 Conflict
    r_stale = await client.post(
        "/api/v1/memory/upsert",
        headers=ha,
        json={
            "tier": "long_term",
            "scope": "shared",
            "memory_key": "architecture.retry_policy",
            "content": "Conflicting overwrite",
            "expected_version": 1,
        },
    )
    assert r_stale.status_code == 409

    # User B cannot see User A's memory in semantic search
    sb = await client.post(
        "/api/v1/memory/search",
        headers=hb,
        json={"query": "exponential backoff retry policy", "token_budget": 1000},
    )
    assert sb.status_code == 200
    assert sb.json()["items"] == []


async def test_memory_semantic_search_token_budget_and_purge(client: AsyncClient) -> None:
    session = await register_and_login(client, "p6-search@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}

    task_res = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Design payment ledger", "description": "Audit idempotency", "priority": "normal"},
    )
    task_id = task_res.json()["id"]

    # Create task-scoped short-term unpinned, pinned, and global long-term entries
    await client.post(
        "/api/v1/memory",
        headers=headers,
        json={
            "tier": "short_term",
            "scope": "task",
            "task_id": task_id,
            "memory_key": "ledger.idempotency_key",
            "content": "Always enforce unique idempotency keys on ledger writes.",
            "importance": "high",
            "pinned": False,
        },
    )
    await client.post(
        "/api/v1/memory",
        headers=headers,
        json={
            "tier": "short_term",
            "scope": "global",
            "memory_key": "session.keep_me",
            "content": "Pinned short-term operational rule.",
            "importance": "medium",
            "pinned": True,
        },
    )
    await client.post(
        "/api/v1/memory",
        headers=headers,
        json={
            "tier": "long_term",
            "scope": "shared",
            "memory_key": "filler.large_note",
            "content": "filler " * 200,
            "importance": "low",
            "pinned": False,
        },
    )

    # Search with tight token budget excludes oversized filler & boosts task-scoped entry
    search_res = await client.post(
        "/api/v1/memory/search",
        headers=headers,
        json={
            "query": "idempotency keys ledger",
            "task_id": task_id,
            "token_budget": 120,
            "limit": 10,
        },
    )
    assert search_res.status_code == 200
    body = search_res.json()
    assert body["used_tokens"] <= 120
    keys = [i["memory_key"] for i in body["items"]]
    assert keys[0] == "ledger.idempotency_key"
    assert "filler.large_note" not in keys

    # Purge unpinned short-term entries preserves pinned & long-term
    purge_res = await client.post(
        "/api/v1/memory/purge",
        headers=headers,
        json={"tier": "short_term"},
    )
    assert purge_res.status_code == 200
    assert purge_res.json()["deleted_count"] == 1

    remaining = (await client.get("/api/v1/memory", headers=headers)).json()["items"]
    rem_keys = {m["memory_key"] for m in remaining}
    assert "ledger.idempotency_key" not in rem_keys
    assert "session.keep_me" in rem_keys
    assert "filler.large_note" in rem_keys


async def test_idempotent_agent_message_deduplication_and_tracing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    session = await register_and_login(client, "p6-idem@example.com")
    user_id = UUID(session["user"]["id"])

    task = Task(
        user_id=user_id,
        title="Idempotency check",
        description="Verify duplicate message safety",
        priority="normal",
        status="running",
        progress=10,
        stage_summary="Running",
    )
    db_session.add(task)
    await db_session.flush()
    execution = TaskExecution(
        task_id=task.id,
        user_id=user_id,
        status="running",
        stage_name="Running",
    )
    db_session.add(execution)
    await db_session.commit()
    exec_id = execution.id
    task_id = task.id

    m1 = await _record_message(
        execution_id=exec_id,
        task_id=task_id,
        user_id=user_id,
        from_agent=None,
        to_agent=None,
        from_codename="COORD-00",
        to_codename="PLAN-01",
        message_type="delegation",
        stage_name="coordinator",
        content="Dispatch objective to planner",
        idempotency_key="coord-plan-001",
        correlation_id="corr-xyz-123",
    )
    # Duplicate delivery with same idempotency_key must return original row
    m2 = await _record_message(
        execution_id=exec_id,
        task_id=task_id,
        user_id=user_id,
        from_agent=None,
        to_agent=None,
        from_codename="COORD-00",
        to_codename="PLAN-01",
        message_type="delegation",
        stage_name="coordinator",
        content="Duplicate retry payload",
        idempotency_key="coord-plan-001",
        correlation_id="corr-xyz-123",
    )
    assert m1.id == m2.id

    rows = list(
        (await db_session.execute(select(AgentMessage).where(AgentMessage.execution_id == exec_id)))
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].correlation_id == "corr-xyz-123"
    assert rows[0].delivery_status == "delivered"
