"""Authentication, JWT, refresh token rotation, logout, and user profile tests."""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from tests.conftest import register_and_login


async def test_register_login_and_me_flow(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Register user, verify password is not plain text, login, and query /auth/me."""
    reg_payload = await register_and_login(
        client,
        email="ada@example.com",
        password="AdaPassword!2026",
        full_name="Ada Lovelace",
        organization="Analytical Engines",
    )
    assert reg_payload["user"]["email"] == "ada@example.com"
    assert "hashed_password" not in reg_payload["user"]
    assert reg_payload["tokens"]["token_type"] == "bearer"
    assert reg_payload["user"]["preferences"]["workspace_name"] == "RK-NEURAL OS"

    # Verify DB stores Argon2 hash rather than plain text
    user_row = (
        await db_session.execute(
            select(User).where(User.email == "ada@example.com")
        )
    ).scalar_one()
    assert user_row.hashed_password != "AdaPassword!2026"
    assert user_row.hashed_password.startswith("$argon2id$")

    # Duplicate email returns 409 conflict
    dup_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "ada@example.com",
            "password": "AdaPassword!2026",
            "full_name": "Ada Duplicate",
        },
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["code"] == "conflict"

    # Login with valid credentials
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "ada@example.com", "password": "AdaPassword!2026"},
    )
    assert login_resp.status_code == 200
    access_token = login_resp.json()["tokens"]["access_token"]

    # Login with invalid credentials
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "ada@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["code"] == "unauthorized"

    # /auth/me returns current authenticated user
    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "ada@example.com"


async def test_unauthorized_api_access_rejected(client: AsyncClient) -> None:
    """Protected routes reject missing, malformed, and wrong-type JWT tokens."""
    protected_routes = [
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/users/me"),
        ("GET", "/api/v1/tasks"),
        ("GET", "/api/v1/agents"),
        ("GET", "/api/v1/documents"),
        ("GET", "/api/v1/memory"),
        ("GET", "/api/v1/executions"),
        ("GET", "/api/v1/analytics/overview"),
    ]
    for method, path in protected_routes:
        resp = await client.request(method, path)
        assert resp.status_code == 401, f"{method} {path} did not return 401"
        assert resp.json()["code"] == "unauthorized"

    # Refresh token must not be accepted as an access token
    session = await register_and_login(client, email="tokencheck@example.com")
    refresh_token = session["tokens"]["refresh_token"]
    wrong_type_resp = await client.get(
        "/api/v1/tasks",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert wrong_type_resp.status_code == 401


async def test_refresh_token_rotation_reuse_detection_and_logout(
    client: AsyncClient,
) -> None:
    """Verify refresh rotation issues new pair and reuse/logout revokes tokens."""
    session = await register_and_login(client, email="rotate@example.com")
    access_1 = session["tokens"]["access_token"]
    refresh_1 = session["tokens"]["refresh_token"]

    # Rotate refresh_1 -> refresh_2
    rot_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_1},
    )
    assert rot_resp.status_code == 200
    refresh_2 = rot_resp.json()["tokens"]["refresh_token"]
    access_2 = rot_resp.json()["tokens"]["access_token"]
    assert refresh_2 != refresh_1

    # Reusing already-rotated refresh_1 must fail and revoke user's active refresh_2
    reuse_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_1},
    )
    assert reuse_resp.status_code == 401

    revoked_2_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_2},
    )
    assert revoked_2_resp.status_code == 401

    # Re-login and test explicit logout revocation
    relogin = await client.post(
        "/api/v1/auth/login",
        json={"email": "rotate@example.com", "password": "StrongPass!2026"},
    )
    assert relogin.status_code == 200
    new_access = relogin.json()["tokens"]["access_token"]
    new_refresh = relogin.json()["tokens"]["refresh_token"]

    logout_resp = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_refresh},
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert logout_resp.status_code == 200

    after_logout = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_refresh},
    )
    assert after_logout.status_code == 401
    assert access_1 and access_2


async def test_user_profile_update_and_account_deletion(client: AsyncClient) -> None:
    """Verify GET/PATCH/DELETE /users/me and preference persistence."""
    session = await register_and_login(client, email="profile@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}

    patch_resp = await client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={
            "full_name": "Grace Hopper",
            "organization": "Compiler Core",
            "preferences": {
                "default_priority": "high",
                "accent_theme": "violet",
                "max_agent_hops": 12,
                "health_poll_seconds": 45,
            },
        },
    )
    assert patch_resp.status_code == 200
    body = patch_resp.json()
    assert body["full_name"] == "Grace Hopper"
    assert body["organization"] == "Compiler Core"
    assert body["preferences"]["default_priority"] == "high"
    assert body["preferences"]["accent_theme"] == "violet"
    assert body["preferences"]["max_agent_hops"] == 12
    assert body["preferences"]["health_poll_seconds"] == 45

    del_resp = await client.delete("/api/v1/users/me", headers=headers)
    assert del_resp.status_code == 204

    after_del = await client.get("/api/v1/users/me", headers=headers)
    assert after_del.status_code == 401
