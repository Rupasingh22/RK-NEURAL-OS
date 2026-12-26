"""Shared async pytest fixtures backed by PostgreSQL test database."""

from collections.abc import AsyncIterator

from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.base import Base
import app.db.session as db_session_module
import app.models  # noqa: F401
from app.main import app


@pytest.fixture
async def db_engine() -> AsyncIterator[AsyncEngine]:
    """Provision clean schema in PostgreSQL test database for each test."""
    settings = get_settings()
    test_url = settings.test_database_url or settings.database_url
    if test_url == settings.database_url and "test" not in test_url.lower():
        raise RuntimeError(
            "TEST_DATABASE_URL must point to a dedicated test database."
        )

    engine = create_async_engine(test_url, poolclass=NullPool, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        table_names = [table.name for table in reversed(Base.metadata.sorted_tables)]
        if table_names:
            await conn.execute(
                text(f"TRUNCATE TABLE {', '.join(table_names)} RESTART IDENTITY CASCADE")
            )

    prev_engine = db_session_module._engine
    prev_factory = db_session_module._session_factory
    db_session_module._engine = engine
    db_session_module._session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    try:
        yield engine
    finally:
        db_session_module._engine = prev_engine
        db_session_module._session_factory = prev_factory
        await engine.dispose()


@pytest.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Yield an async SQLAlchemy session bound to the test database."""
    factory = db_session_module.get_session_factory()
    async with factory() as session:
        yield session


@pytest.fixture
async def client(db_engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    """Yield an httpx AsyncClient wired to the FastAPI ASGI app."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


async def register_and_login(
    client: AsyncClient,
    email: str,
    password: str = "StrongPass!2026",
    full_name: str = "Test Operator",
    organization: str | None = "RK Labs",
) -> dict:
    """Helper to register a user and return the full AuthSession JSON payload."""
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "organization": organization,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()
