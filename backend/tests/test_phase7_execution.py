"""Phase 7 tests: controlled allowlisted tool execution, SHA-256 approval binding, sandbox, rollback, and isolation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import shutil
from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import update

from app.db.session import get_session_factory
from app.engine.tools import WORKSPACE_BASE
from app.models.execution_step import ExecutionStep
from tests.conftest import register_and_login


async def _create_task_and_exec(client: AsyncClient, headers: dict[str, str], title: str) -> str:
    t_res = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": title, "description": "Phase 7 controlled execution test.", "priority": "normal"},
    )
    assert t_res.status_code == 201
    task_id = t_res.json()["id"]
    execs = (await client.get(f"/api/v1/executions?task_id={task_id}", headers=headers)).json()["items"]
    assert len(execs) >= 1
    return execs[0]["id"]


async def test_tool_registry_and_unallowlisted_rejected(client: AsyncClient) -> None:
    session = await register_and_login(client, "p7-tools@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}
    exec_id = await _create_task_and_exec(client, headers, "Registry check")

    tools = (await client.get("/api/v1/tools", headers=headers)).json()
    names = {t["name"] for t in tools}
    assert {"workspace_list_files", "workspace_read_file", "workspace_write_file", "data_transform_json", "safe_compute", "approved_http_get"} == names

    bad = await client.post(
        f"/api/v1/executions/{exec_id}/steps",
        headers=headers,
        json={"tool_name": "shell_exec", "input_payload": {"cmd": "dir"}},
    )
    assert bad.status_code == 403


async def test_safe_compute_json_transform_and_idempotency(client: AsyncClient) -> None:
    session = await register_and_login(client, "p7-safe@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}
    exec_id = await _create_task_and_exec(client, headers, "Safe compute")

    # Propose same idempotency_key twice -> single row
    s1 = await client.post(
        f"/api/v1/executions/{exec_id}/steps",
        headers=headers,
        json={"tool_name": "safe_compute", "input_payload": {"expression": "(10 + 5) * 2 + sqrt(16)"}, "idempotency_key": "calc-1"},
    )
    s2 = await client.post(
        f"/api/v1/executions/{exec_id}/steps",
        headers=headers,
        json={"tool_name": "safe_compute", "input_payload": {"expression": "(10 + 5) * 2 + sqrt(16)"}, "idempotency_key": "calc-1"},
    )
    assert s1.status_code == 201 and s2.status_code == 201
    assert s1.json()["id"] == s2.json()["id"]
    step_id = s1.json()["id"]

    run_res = await client.post(f"/api/v1/executions/{exec_id}/steps/{step_id}/run", headers=headers)
    assert run_res.status_code == 200
    assert run_res.json()["status"] == "completed"
    assert run_res.json()["output_payload"]["result"] == 34.0

    # Non-reversible rollback clearly reports 409
    rb = await client.post(f"/api/v1/executions/{exec_id}/steps/{step_id}/rollback", headers=headers)
    assert rb.status_code == 409

    # Code injection in safe_compute is blocked cleanly
    inj_step = (
        await client.post(
            f"/api/v1/executions/{exec_id}/steps",
            headers=headers,
            json={"tool_name": "safe_compute", "input_payload": {"expression": "__import__('os').system('whoami')"}},
        )
    ).json()
    inj_run = (await client.post(f"/api/v1/executions/{exec_id}/steps/{inj_step['id']}/run", headers=headers)).json()
    assert inj_run["status"] == "failed"
    assert "Disallowed" in inj_run["error_message"]


async def test_workspace_approval_hash_binding_write_read_rollback_and_isolation(client: AsyncClient) -> None:
    a = await register_and_login(client, "p7-ws-a@example.com")
    b = await register_and_login(client, "p7-ws-b@example.com")
    uid_a = UUID(a["user"]["id"])
    ha = {"Authorization": f"Bearer {a['tokens']['access_token']}"}
    hb = {"Authorization": f"Bearer {b['tokens']['access_token']}"}

    try:
        exec_a = await _create_task_and_exec(client, ha, "Workspace write approval")
        exec_b = await _create_task_and_exec(client, hb, "User B task")

        # Propose medium-risk write -> awaits approval
        step = (
            await client.post(
                f"/api/v1/executions/{exec_a}/steps",
                headers=ha,
                json={"tool_name": "workspace_write_file", "input_payload": {"path": "docs/note.md", "content": "Approved output"}},
            )
        ).json()
        assert step["status"] == "awaiting_approval"
        assert step["requires_approval"] is True
        step_id = step["id"]
        action_hash = step["action_hash"]

        # Running before approval is forbidden (403)
        pre = await client.post(f"/api/v1/executions/{exec_a}/steps/{step_id}/run", headers=ha)
        assert pre.status_code == 403

        # Wrong action hash rejected (409)
        bad_hash = await client.post(
            f"/api/v1/executions/{exec_a}/steps/{step_id}/decide",
            headers=ha,
            json={"decision": "approve", "expected_action_hash": "0" * 64},
        )
        assert bad_hash.status_code == 409

        # User B cannot access or approve User A's step
        assert (await client.get(f"/api/v1/executions/{exec_a}/steps", headers=hb)).status_code == 404
        assert (
            await client.post(
                f"/api/v1/executions/{exec_a}/steps/{step_id}/decide",
                headers=hb,
                json={"decision": "approve", "expected_action_hash": action_hash},
            )
        ).status_code == 404

        # Approve with exact hash & run
        ok_dec = await client.post(
            f"/api/v1/executions/{exec_a}/steps/{step_id}/decide",
            headers=ha,
            json={"decision": "approve", "expected_action_hash": action_hash, "note": "Verified safe path"},
        )
        assert ok_dec.status_code == 200
        assert ok_dec.json()["status"] == "approved"

        run_w = await client.post(f"/api/v1/executions/{exec_a}/steps/{step_id}/run", headers=ha)
        assert run_w.status_code == 200
        assert run_w.json()["status"] == "completed"

        # User B cannot see User A's file
        list_b = (
            await client.post(
                f"/api/v1/executions/{exec_b}/steps",
                headers=hb,
                json={"tool_name": "workspace_list_files", "input_payload": {}},
            )
        ).json()
        run_lb = (await client.post(f"/api/v1/executions/{exec_b}/steps/{list_b['id']}/run", headers=hb)).json()
        assert run_lb["output_payload"]["files"] == []

        # Path traversal & .env read blocked
        trav = (
            await client.post(
                f"/api/v1/executions/{exec_a}/steps",
                headers=ha,
                json={"tool_name": "workspace_read_file", "input_payload": {"path": "../../.env"}},
            )
        ).json()
        trav_run = (await client.post(f"/api/v1/executions/{exec_a}/steps/{trav['id']}/run", headers=ha)).json()
        assert trav_run["status"] == "failed"
        assert "forbidden" in trav_run["error_message"].lower()

        # Rollback deletes newly created file cleanly
        rb = await client.post(f"/api/v1/executions/{exec_a}/steps/{step_id}/rollback", headers=ha)
        assert rb.status_code == 200
        assert rb.json()["status"] == "rolled_back"
        assert rb.json()["output_payload"]["rollback"]["action"] == "deleted_created_file"
    finally:
        for uid in (uid_a, UUID(b["user"]["id"])):
            shutil.rmtree(WORKSPACE_BASE / str(uid), ignore_errors=True)


async def test_step_cancellation_expiry_ssrf_secret_and_retry_limits(client: AsyncClient) -> None:
    session = await register_and_login(client, "p7-hardening@example.com")
    uid = UUID(session["user"]["id"])
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}
    try:
        exec_id = await _create_task_and_exec(client, headers, "Phase 7 hardening")

        # 1. Cancel awaiting_approval step -> cannot execute afterward
        to_cancel = (
            await client.post(
                f"/api/v1/executions/{exec_id}/steps",
                headers=headers,
                json={"tool_name": "workspace_write_file", "input_payload": {"path": "tmp.txt", "content": "x"}},
            )
        ).json()
        cancel_res = await client.post(
            f"/api/v1/executions/{exec_id}/steps/{to_cancel['id']}/cancel",
            headers=headers,
        )
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "cancelled"
        assert (
            await client.post(f"/api/v1/executions/{exec_id}/steps/{to_cancel['id']}/run", headers=headers)
        ).status_code == 403

        # 2. Approval expiry prevents execution
        exp_step = (
            await client.post(
                f"/api/v1/executions/{exec_id}/steps",
                headers=headers,
                json={"tool_name": "workspace_write_file", "input_payload": {"path": "exp.txt", "content": "late"}},
            )
        ).json()
        await client.post(
            f"/api/v1/executions/{exec_id}/steps/{exp_step['id']}/decide",
            headers=headers,
            json={"decision": "approve", "expected_action_hash": exp_step["action_hash"], "note": "Approve then expire"},
        )
        factory = get_session_factory()
        async with factory() as db:
            await db.execute(
                update(ExecutionStep)
                .where(ExecutionStep.id == UUID(exp_step["id"]))
                .values(approved_at=datetime.now(timezone.utc) - timedelta(hours=25))
            )
            await db.commit()
        exp_run = await client.post(
            f"/api/v1/executions/{exec_id}/steps/{exp_step['id']}/run", headers=headers
        )
        assert exp_run.status_code == 403
        assert "expired" in exp_run.json()["detail"].lower()

        # 3. Secret .env.staging blocked
        env_step = (
            await client.post(
                f"/api/v1/executions/{exec_id}/steps",
                headers=headers,
                json={"tool_name": "workspace_read_file", "input_payload": {"path": ".env.staging"}, "max_attempts": 1},
            )
        ).json()
        env_run = (await client.post(f"/api/v1/executions/{exec_id}/steps/{env_step['id']}/run", headers=headers)).json()
        assert env_run["status"] == "failed"
        assert "forbidden" in env_run["error_message"].lower()

        # 4. Retry exhaustion (max_attempts=1 -> 409)
        exhausted = await client.post(
            f"/api/v1/executions/{exec_id}/steps/{env_step['id']}/run", headers=headers
        )
        assert exhausted.status_code == 409

        # 5. SSRF protection on approved_http_get (localhost blocked even after approval)
        ssrf = (
            await client.post(
                f"/api/v1/executions/{exec_id}/steps",
                headers=headers,
                json={"tool_name": "approved_http_get", "input_payload": {"url": "https://localhost/admin"}},
            )
        ).json()
        await client.post(
            f"/api/v1/executions/{exec_id}/steps/{ssrf['id']}/decide",
            headers=headers,
            json={"decision": "approve", "expected_action_hash": ssrf["action_hash"]},
        )
        ssrf_run = (await client.post(f"/api/v1/executions/{exec_id}/steps/{ssrf['id']}/run", headers=headers)).json()
        assert ssrf_run["status"] == "failed"
        assert "ssrf" in ssrf_run["error_message"].lower()

        # 6. Duplicate run on completed step is idempotent (attempt_count stays 1)
        calc = (
            await client.post(
                f"/api/v1/executions/{exec_id}/steps",
                headers=headers,
                json={"tool_name": "safe_compute", "input_payload": {"expression": "7 * 6"}},
            )
        ).json()
        r1 = (await client.post(f"/api/v1/executions/{exec_id}/steps/{calc['id']}/run", headers=headers)).json()
        r2 = (await client.post(f"/api/v1/executions/{exec_id}/steps/{calc['id']}/run", headers=headers)).json()
        assert r1["status"] == "completed" and r2["status"] == "completed"
        assert r1["attempt_count"] == 1 and r2["attempt_count"] == 1
        assert r2["output_payload"]["result"] == 42
    finally:
        shutil.rmtree(WORKSPACE_BASE / str(uid), ignore_errors=True)
