"""Phase 10 production readiness tests: liveness probe, config validation, and artifact presence."""

from __future__ import annotations

from pathlib import Path

from httpx import AsyncClient

from app.core.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]


async def test_liveness_and_readiness_probes(client: AsyncClient) -> None:
    live = await client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json() == {"status": "alive"}
    assert live.headers.get("X-Content-Type-Options") == "nosniff"
    assert live.headers.get("X-Frame-Options") == "DENY"

    ready = await client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "database": "connected"}


def test_production_config_parses_trusted_hosts_and_redis_url() -> None:
    cfg = Settings(
        database_url="postgresql+asyncpg://user:pass@127.0.0.1:5432/db",
        jwt_secret_key="x" * 40,
        trusted_hosts="api.example.com, 127.0.0.1",
        redis_url="redis://127.0.0.1:6379/0",
    )
    assert cfg.trusted_hosts == ["api.example.com", "127.0.0.1"]
    assert cfg.redis_url == "redis://127.0.0.1:6379/0"


def test_deployment_and_recovery_artifacts_exist() -> None:
    expected = [
        REPO_ROOT / "backend" / "Dockerfile",
        REPO_ROOT / "frontend" / "Dockerfile",
        REPO_ROOT / "frontend" / "nginx.conf",
        REPO_ROOT / "docker-compose.yml",
        REPO_ROOT / "scripts" / "backup_db.ps1",
        REPO_ROOT / "scripts" / "restore_db.ps1",
        REPO_ROOT / ".github" / "workflows" / "ci.yml",
        REPO_ROOT / "docs" / "DEPLOYMENT.md",
    ]
    for path in expected:
        assert path.exists(), f"Missing Phase 10 artifact: {path}"
