"""Database connectivity, health endpoint, and security primitive tests."""

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.security import hash_password, verify_password
from app.db.session import check_db_connection


async def test_database_connection_and_select_one(db_engine: AsyncEngine) -> None:
    """Verify async SQLAlchemy + asyncpg connection to PostgreSQL."""
    async with db_engine.connect() as conn:
        result = await conn.execute(text("SELECT 1"))
        assert result.scalar_one() == 1

    assert await check_db_connection() is True


async def test_health_endpoint_preserved_and_connected(client: AsyncClient) -> None:
    """Verify existing /api/v1/health endpoint reports healthy + connected DB."""
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["service"] == "RK-NEURAL OS"
    assert payload["database"] == "connected"
    assert "version" in payload
    assert "environment" in payload
    assert "timestamp" in payload
    assert response.headers.get("X-Request-ID")


async def test_argon2_password_hashing_and_verification() -> None:
    """Verify Argon2id password hashing never stores plain text."""
    plain = "NeuralPlatform!2026"
    hashed = hash_password(plain)
    assert hashed != plain
    assert hashed.startswith("$argon2id$")
    assert verify_password(plain, hashed) is True
    assert verify_password("WrongPassword!123", hashed) is False
