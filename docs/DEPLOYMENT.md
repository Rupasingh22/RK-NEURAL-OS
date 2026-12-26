# RK-NEURAL OS — Production Deployment, Migration & Recovery Guide

## 1. Prerequisites
- **PostgreSQL 16** (with `pgvector` extension enabled by a superuser for native vector search)
- **Python 3.13** (`backend/.venv`)
- **Node.js 20+** (`frontend/`)
- **Optional:** Docker 29+ (`docker-compose.yml`), Redis 7+ (for multi-worker rate limiting)

## 2. Enabling Native `pgvector` (Optional Superuser Step)
If `pgvector` is installed on the PostgreSQL host but not yet enabled in the database, run as the `postgres` superuser:

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h 127.0.0.1 -d rk_neural_os -c "CREATE EXTENSION IF NOT EXISTS vector;"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h 127.0.0.1 -d rk_neural_os_test -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

When `pgvector` is not enabled, RK-NEURAL OS transparently falls back to `postgresql_jsonb_cosine_fallback` + BM25-inspired keyword retrieval.

## 3. Environment Variables
Copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env`.
- Never commit `.env` files or API keys.
- Generate a strong `JWT_SECRET_KEY`:
  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

## 4. Database Migrations & Rollback
Current head: **`0006_phase8_rag_eval`**

```powershell
cd backend
.\.venv\Scripts\alembic.exe current
.\.venv\Scripts\alembic.exe upgrade head
# Rollback one revision (only after backing up!):
.\.venv\Scripts\alembic.exe downgrade -1
```

## 5. Backup & Recovery (Windows PowerShell)
Backups are stored on `D:\new-project\RK-NEURAL-OS\backups`.

```powershell
.\scripts\backup_db.ps1 -DbName rk_neural_os -DbUser rk_neural
# Always test restores against a SEPARATE database:
.\scripts\restore_db.ps1 -BackupFile "D:\new-project\RK-NEURAL-OS\backups\rk_neural_os_YYYYMMDD_HHMMSS.dump" -TargetDb rk_neural_os_restore_test
```

## 6. Docker Deployment (Full Stack Profile)
```powershell
docker compose --profile full build
docker compose --profile full up -d
```
- Backend: `http://127.0.0.1:8000` (health: `/api/v1/health`, readiness: `/api/v1/health/ready`, liveness: `/api/v1/health/live`)
- Frontend: `http://127.0.0.1:8080` (Nginx health: `/healthz`)

## 7. Security Controls
- Argon2id password hashing + JWT access/refresh rotation & reuse detection
- Strict per-user database and workspace isolation
- Allowlisted Phase 7 tool sandbox (no shell execution) with SHA-256 approval binding
- HTTP security headers (`nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`, `COOP`, HSTS in production)
- Sliding-window rate limiting (`X-RateLimit-*` + `429 Retry-After`)
- Indirect prompt-injection screening on untrusted RAG chunks
- Secret filename blocking (`.env`, `.env.*`, `.pem`, `.key`, etc.)

## 8. Troubleshooting
- **401 on `/api/v1/system/metrics`:** Expected when unauthenticated; pass `Authorization: Bearer <access_token>`.
- **RAG shows `JSONB FALLBACK`:** Normal until `CREATE EXTENSION vector;` is executed by a PostgreSQL superuser.
- **No LLM response (`503`):** Set `GEMINI_API_KEY` (or another supported provider key) in `backend/.env` and restart the backend.
