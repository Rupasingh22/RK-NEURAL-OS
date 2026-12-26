# RK-NEURAL OS

**Autonomous Multi-Agent Intelligence and Execution Platform**

> **Status:** Phases 1–10 Complete (Production Ready)  
> FastAPI + PostgreSQL 16 (SQLAlchemy 2.x async + Alembic head `0006_phase8_rag_eval`) + LangGraph 10-Agent Orchestration + Controlled Execution (`EXEC-08`) + Hybrid RAG & Evaluation + Security & Performance Telemetry + React 18 / TypeScript / Vite / Tailwind CSS v3 + Docker & CI/CD.  
> See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for production deployment, `pgvector` activation, backup/restore, and security documentation.

---

## Architecture Overview

```text
RK-NEURAL-OS/
├── backend/            # Python 3.13 + FastAPI + SQLAlchemy 2.x Async + Alembic + pytest
├── frontend/           # React 18 + TypeScript + Vite + Tailwind CSS v3 client
├── docs/               # Architecture & ER schema documentation
├── docker-compose.yml  # Optional PostgreSQL 16 service when Docker is available
├── .gitignore
└── README.md
```

### Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS 3, React Router v7, Lucide Icons
- **Backend:** Python 3.13, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings
- **Database & Migrations:** PostgreSQL 16, SQLAlchemy 2.x (async), `asyncpg`, Alembic
- **Security:** Argon2id (`argon2-cffi`), JWT (`PyJWT`) with refresh token rotation and revocation
- **Testing:** `pytest`, `pytest-asyncio`, `httpx`
- **Deferred (Phase 4+):** Redis, LangGraph, LLM integrations, autonomous agent execution

---

## Phase 3 Setup & Local Development (Windows PowerShell)

### Prerequisites

- **Node.js:** v20+
- **npm:** v10+
- **Python:** 3.11+ (verified on 3.13.1)
- **PostgreSQL:** PostgreSQL 16 (local installation or Docker Desktop via `docker-compose.yml`)

---

### 1. PostgreSQL Database Initialization

#### Option A: Using Local PostgreSQL 16 (Windows PowerShell)

Create the application role and both main + test databases using `psql`:

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE USER rk_neural WITH PASSWORD 'your_strong_local_password';"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE DATABASE rk_neural_os OWNER rk_neural;"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE DATABASE rk_neural_os_test OWNER rk_neural;"
```

#### Option B: Using Docker Compose (if Docker is installed)

```powershell
docker compose up -d postgres
```

---

### 2. Backend Setup & Migrations (`backend/`)

Create and activate a Python virtual environment, install dependencies, and configure `.env`:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend\.env` to set:
- `DATABASE_URL` and `TEST_DATABASE_URL` with your PostgreSQL credentials.
- `JWT_SECRET_KEY` generated via:
  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

Apply Alembic migrations to initialize the schema:

```powershell
alembic upgrade head
```

Verify rollback and re-application (optional):

```powershell
alembic downgrade base
alembic upgrade head
```

Run the backend development server:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Run automated backend tests:

```powershell
pytest -v
```

Verify API endpoints:
- Health Check: `http://127.0.0.1:8000/api/v1/health`
- OpenAPI Docs: `http://127.0.0.1:8000/docs`

---

### 3. Frontend Setup (`frontend/`)

```powershell
cd frontend
npm install
Copy-Item .env.example .env
```

Run TypeScript check, production build, or dev server:

```powershell
npm run typecheck
npm run build
npm run dev
```

The frontend runs on `http://127.0.0.1:5173`.

---

## Environment Variables

Example templates are provided without secrets:
- [`backend/.env.example`](backend/.env.example)
- [`frontend/.env.example`](frontend/.env.example)

Never commit `.env` files containing credentials, database passwords, or JWT keys.

---

## Phase Roadmap

- **Phase 1 (Complete):** Core repository layout, FastAPI service foundation, React/Vite/Tailwind v3 workspace, health-check API.
- **Phase 2 (Complete):** 9-route enterprise UI control plane and visualization components.
- **Phase 3 (Complete):** PostgreSQL async persistence, 10-table schema + Alembic migrations, Argon2id/JWT auth with refresh rotation, user-isolated REST API under `/api/v1`, typed frontend integration, and async pytest suite.
- **Phase 4+ (Planned):** Redis state/broker layer, LangGraph multi-agent orchestration, LLM provider bindings, and autonomous task execution.
