# RK-NEURAL OS — Architecture & Database Reference (Phase 3)

## 1. Purpose

`RK-NEURAL OS` is an Autonomous Multi-Agent Intelligence and Execution Platform.
Phase 3 establishes production-oriented PostgreSQL persistence, Argon2id + JWT authentication, refresh token rotation/revocation, user-level data isolation, Alembic migrations, and typed frontend API integration. Autonomous AI task execution (LangGraph, LLM providers, Redis) remains intentionally deferred to Phase 4+.

---

## 2. Backend Architecture (`backend/app/`)

Clean layered architecture:

- `core/config.py`: Typed environment configuration via `pydantic-settings` (no hardcoded secrets or database credentials).
- `core/logging.py`: Structured logging (`StructuredFormatter`) with per-request `X-Request-ID` correlation context.
- `core/security.py`: Argon2id password hashing/verification (`argon2-cffi`), JWT access/refresh token creation & validation (`PyJWT`), SHA-256 refresh token digesting.
- `core/exceptions.py`: Centralized domain exceptions (`AppError`, `NotFoundError`, `ConflictError`, `UnauthorizedError`, `ForbiddenError`) and FastAPI handlers for validation, integrity, and unexpected errors.
- `db/base.py` & `db/session.py`: SQLAlchemy 2.x declarative base with PostgreSQL naming conventions, `TimestampMixin`, async engine/session lifecycle, and `check_db_connection()` health probe.
- `models/`: 10 SQLAlchemy 2.x ORM tables (`users`, `refresh_tokens`, `user_preferences`, `agents`, `agent_configurations`, `tasks`, `task_executions`, `execution_logs`, `documents`, `memory_entries`).
- `repositories/`: Isolated async database query/mutation layer enforcing `user_id` scoping on every query.
- `services/`: Business logic orchestration, transaction boundaries, and token rotation/reuse detection.
- `schemas/`: Strict Pydantic v2 request/response contracts and paginated envelopes.
- `api/deps.py` & `api/v1/endpoints/`: FastAPI HTTP controllers under `/api/v1`.

---

## 3. Database Schema & Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o| user_preferences : has
    users ||--o{ refresh_tokens : owns
    users ||--o{ agents : owns
    users ||--o{ tasks : owns
    users ||--o{ documents : owns
    users ||--o{ memory_entries : owns
    agents ||--o| agent_configurations : configured_by
    agents ||--o{ tasks : assigned_to
    agents ||--o{ task_executions : executes
    tasks ||--o{ task_executions : tracks
    task_executions ||--o{ execution_logs : emits

    users {
        uuid id PK
        string email UK
        string full_name
        string organization
        string hashed_password
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    refresh_tokens {
        uuid id PK
        uuid user_id FK
        string token_jti UK
        string token_hash
        timestamptz expires_at
        timestamptz revoked_at
        string replaced_by_jti
        timestamptz created_at
    }
    user_preferences {
        uuid id PK
        uuid user_id FK
        string workspace_name
        string default_priority
        string telemetry_mode
        string accent_theme
        boolean compact_density
        boolean glass_effects
        boolean reduced_motion
        string default_provider_slot
        string default_model_slot
        int max_agent_hops
        boolean require_verification_gate
        boolean strict_schema_validation
        int health_poll_seconds
        int log_retention_days
    }
    agents {
        uuid id PK
        uuid user_id FK
        string role_key
        string codename
        string name
        string role_title
        text description
        string status
        boolean enabled
        jsonb capabilities
    }
    agent_configurations {
        uuid id PK
        uuid agent_id FK
        uuid user_id FK
        string model_slot
        float temperature
        int max_tokens
        int concurrency_limit
        jsonb tool_access
    }
    tasks {
        uuid id PK
        uuid user_id FK
        uuid assigned_agent_id FK
        string title
        text description
        string priority
        string status
        string stage_summary
        int progress
    }
    task_executions {
        uuid id PK
        uuid task_id FK
        uuid user_id FK
        uuid agent_id FK
        string status
        string stage_name
        timestamptz started_at
        timestamptz completed_at
        int duration_ms
        text error_message
    }
    execution_logs {
        uuid id PK
        uuid execution_id FK
        uuid user_id FK
        string level
        string component
        text message
        text detail
        timestamptz created_at
    }
    documents {
        uuid id PK
        uuid user_id FK
        string title
        string file_name
        string category
        string mime_type
        int size_bytes
        int indexed_chunks
        text summary
        jsonb tags
    }
    memory_entries {
        uuid id PK
        uuid user_id FK
        string tier
        string memory_key
        text content
        string source
        string importance
        boolean pinned
        string ttl_label
    }
```

---

## 4. Frontend Design (`frontend/src/`)

- `services/apiClient.ts`: Centralized HTTP client with Bearer token injection, automatic refresh-token rotation on `401`, and typed `ApiError` normalization.
- `services/*.ts`: Domain API modules (`auth`, `users`, `tasks`, `agents`, `documents`, `memory`, `executions`, `analytics`, `health`).
- `context/PlatformContext.tsx`: Session lifecycle, live `/api/v1/health` polling, and PostgreSQL-backed state synchronization.
- `pages/AuthPage.tsx`: Registration and sign-in gate using Argon2id + JWT sessions.
- 9 preserved application routes (`/`, `/workspace`, `/agents`, `/orchestration`, `/knowledge`, `/memory`, `/monitor`, `/analytics`, `/settings`) wired to real backend persistence.
