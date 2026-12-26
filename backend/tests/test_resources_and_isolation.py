"""CRUD, data isolation, pagination, validation, and analytics integration tests."""

from uuid import uuid4

from httpx import AsyncClient

from tests.conftest import register_and_login


async def test_task_crud_executions_analytics_and_isolation(
    client: AsyncClient,
) -> None:
    """Verify Task CRUD, persisted execution/logs without AI run, and user isolation."""
    user_a = await register_and_login(client, email="usera@example.com")
    user_b = await register_and_login(client, email="userb@example.com")
    headers_a = {"Authorization": f"Bearer {user_a['tokens']['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['tokens']['access_token']}"}

    # User A fetches provisioned default agents
    agents_resp = await client.get("/api/v1/agents", headers=headers_a)
    assert agents_resp.status_code == 200
    agents_a = agents_resp.json()["items"]
    assert len(agents_a) == 10
    lead_agent_id = agents_a[0]["id"]

    # Create task for User A (persists record only, no AI execution)
    create_resp = await client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={
            "title": "Audit Checkpoint Serialization",
            "description": "Verify PostgreSQL schema and task persistence boundaries.",
            "priority": "high",
            "assigned_agent_id": lead_agent_id,
            "status": "queued",
        },
    )
    assert create_resp.status_code == 201
    task = create_resp.json()
    task_id = task["id"]
    assert task["status"] == "queued"
    assert task["progress"] == 0
    assert "Phase 4" in task["stage_summary"]

    # User B cannot read, update, or delete User A's task
    assert (
        await client.get(f"/api/v1/tasks/{task_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/tasks/{task_id}",
            headers=headers_b,
            json={"title": "Hijacked"},
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/tasks/{task_id}", headers=headers_b)
    ).status_code == 404

    # User B's task list is isolated
    list_b = await client.get("/api/v1/tasks", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0

    # User A updates task
    patch_resp = await client.patch(
        f"/api/v1/tasks/{task_id}",
        headers=headers_a,
        json={"priority": "critical", "status": "completed", "progress": 100},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["priority"] == "critical"
    assert patch_resp.json()["status"] == "completed"

    # Execution history & logs were persisted for the task
    execs_resp = await client.get(
        f"/api/v1/executions?task_id={task_id}", headers=headers_a
    )
    assert execs_resp.status_code == 200
    exec_items = execs_resp.json()["items"]
    assert len(exec_items) == 1
    exec_id = exec_items[0]["id"]
    assert exec_items[0]["status"] == "pending"

    # User B cannot access User A's execution or logs
    assert (
        await client.get(f"/api/v1/executions/{exec_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/executions/{exec_id}/logs", headers=headers_b)
    ).status_code == 404

    logs_resp = await client.get(
        f"/api/v1/executions/{exec_id}/logs", headers=headers_a
    )
    assert logs_resp.status_code == 200
    assert logs_resp.json()["total"] == 1
    assert logs_resp.json()["items"][0]["level"] == "INFO"

    # Analytics reflect persisted data per user
    overview_a = (
        await client.get("/api/v1/analytics/overview", headers=headers_a)
    ).json()
    assert overview_a["total_tasks"] == 1
    assert overview_a["completed_tasks"] == 1
    assert overview_a["total_executions"] == 1

    overview_b = (
        await client.get("/api/v1/analytics/overview", headers=headers_b)
    ).json()
    assert overview_b["total_tasks"] == 0

    tasks_analytics = await client.get("/api/v1/analytics/tasks", headers=headers_a)
    assert tasks_analytics.status_code == 200
    assert tasks_analytics.json()["total_tasks"] == 1

    agents_analytics = await client.get("/api/v1/analytics/agents", headers=headers_a)
    assert agents_analytics.status_code == 200
    assert agents_analytics.json()["total_agents"] == 10

    # Delete task
    del_resp = await client.delete(f"/api/v1/tasks/{task_id}", headers=headers_a)
    assert del_resp.status_code == 204
    assert (
        await client.get(f"/api/v1/tasks/{task_id}", headers=headers_a)
    ).status_code == 404


async def test_agent_configuration_and_status_persistence(
    client: AsyncClient,
) -> None:
    """Verify agent config/status updates persist and are user-isolated."""
    user_a = await register_and_login(client, email="agentowner@example.com")
    user_b = await register_and_login(client, email="agentother@example.com")
    headers_a = {"Authorization": f"Bearer {user_a['tokens']['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['tokens']['access_token']}"}

    agents_a = (await client.get("/api/v1/agents", headers=headers_a)).json()["items"]
    agent_id = agents_a[0]["id"]

    # Update configuration
    cfg_resp = await client.patch(
        f"/api/v1/agents/{agent_id}/configuration",
        headers=headers_a,
        json={
            "model_slot": "Deep Reasoning Tier",
            "temperature": 0.35,
            "max_tokens": 16384,
            "concurrency_limit": 8,
            "tool_access": {
                "knowledge_search": True,
                "memory_read_write": True,
                "code_sandbox": True,
                "external_connectors": False,
            },
        },
    )
    assert cfg_resp.status_code == 200
    cfg_data = cfg_resp.json()["configuration"]
    assert cfg_data["model_slot"] == "Deep Reasoning Tier"
    assert cfg_data["temperature"] == 0.35
    assert cfg_data["max_tokens"] == 16384
    assert cfg_data["concurrency_limit"] == 8
    assert cfg_data["tool_access"]["code_sandbox"] is True

    # Update status
    status_resp = await client.patch(
        f"/api/v1/agents/{agent_id}/status",
        headers=headers_a,
        json={"enabled": False, "status": "idle"},
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["enabled"] is False
    assert status_resp.json()["status"] == "idle"

    # Re-fetch to confirm persistence
    fetched = (await client.get(f"/api/v1/agents/{agent_id}", headers=headers_a)).json()
    assert fetched["enabled"] is False
    assert fetched["configuration"]["max_tokens"] == 16384

    # User B cannot access or mutate User A's agent
    assert (
        await client.patch(
            f"/api/v1/agents/{agent_id}/status",
            headers=headers_b,
            json={"enabled": True},
        )
    ).status_code == 404


async def test_document_metadata_and_memory_crud_with_pagination_and_validation(
    client: AsyncClient,
) -> None:
    """Verify Document metadata, Memory CRUD, pagination, sorting, and error responses."""
    user_a = await register_and_login(client, email="docs@example.com")
    user_b = await register_and_login(client, email="docs2@example.com")
    headers_a = {"Authorization": f"Bearer {user_a['tokens']['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['tokens']['access_token']}"}

    # Document metadata persistence
    doc_ids: list[str] = []
    for idx in range(3):
        resp = await client.post(
            "/api/v1/documents",
            headers=headers_a,
            json={
                "title": f"Architecture Spec {idx}",
                "file_name": f"spec_{idx}.md",
                "category": "Architecture" if idx < 2 else "Runbooks",
                "mime_type": "text/markdown",
                "size_bytes": 1024 * (idx + 1),
                "indexed_chunks": idx + 1,
                "summary": "Persisted spec metadata",
                "tags": ["phase3", "postgres"],
            },
        )
        assert resp.status_code == 201
        doc_ids.append(resp.json()["id"])

    # Pagination & filtering on documents
    page_1 = await client.get(
        "/api/v1/documents?category=Architecture&limit=1&offset=0",
        headers=headers_a,
    )
    assert page_1.status_code == 200
    assert page_1.json()["total"] == 2
    assert len(page_1.json()["items"]) == 1

    # Isolation check on document
    assert (
        await client.get(f"/api/v1/documents/{doc_ids[0]}", headers=headers_b)
    ).status_code == 404

    del_doc = await client.delete(f"/api/v1/documents/{doc_ids[0]}", headers=headers_a)
    assert del_doc.status_code == 204

    # Memory CRUD
    mem_resp = await client.post(
        "/api/v1/memory",
        headers=headers_a,
        json={
            "tier": "long_term",
            "memory_key": "system.db_isolation",
            "content": "Every entity is strictly scoped by user_id.",
            "importance": "high",
            "pinned": True,
        },
    )
    assert mem_resp.status_code == 201
    mem_id = mem_resp.json()["id"]

    mem_patch = await client.patch(
        f"/api/v1/memory/{mem_id}",
        headers=headers_a,
        json={"pinned": False, "content": "Updated memory content"},
    )
    assert mem_patch.status_code == 200
    assert mem_patch.json()["pinned"] is False
    assert mem_patch.json()["content"] == "Updated memory content"

    # Pagination on tasks
    for idx in range(4):
        await client.post(
            "/api/v1/tasks",
            headers=headers_a,
            json={
                "title": f"Task Item {idx}",
                "description": "Pagination test payload description.",
                "priority": "normal",
            },
        )
    paged_tasks = await client.get(
        "/api/v1/tasks?limit=2&offset=1&sort_by=title&sort_order=asc",
        headers=headers_a,
    )
    assert paged_tasks.status_code == 200
    assert paged_tasks.json()["total"] == 4
    assert len(paged_tasks.json()["items"]) == 2
    assert paged_tasks.json()["items"][0]["title"] == "Task Item 1"

    # Validation error (422) & NotFound error (404) structured payloads
    invalid_task = await client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={"title": "A", "description": "x"},
    )
    assert invalid_task.status_code == 422
    assert invalid_task.json()["code"] == "validation_error"

    missing_task = await client.get(f"/api/v1/tasks/{uuid4()}", headers=headers_a)
    assert missing_task.status_code == 404
    assert missing_task.json()["code"] == "not_found"

    # Delete memory
    assert (
        await client.delete(f"/api/v1/memory/{mem_id}", headers=headers_a)
    ).status_code == 204
