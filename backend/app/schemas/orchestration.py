"""Phase 4 orchestration, LLM provider, agent message, and checkpoint schemas."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LLMProviderStatus(BaseModel):
    """Secret-free readiness status for a configured LLM provider."""

    id: str
    label: str
    configured: bool
    requires_api_key: bool
    env_var_hint: str
    default_model: str
    base_url: str | None


class LLMProvidersResponse(BaseModel):
    """Aggregate LLM readiness response."""

    ready: bool
    active_provider: str | None
    active_model: str | None
    providers: list[LLMProviderStatus]


class LLMTestRequest(BaseModel):
    """Request to run a live connectivity probe against a configured LLM provider."""

    provider: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=120)
    prompt: str = Field(
        default="Reply with the single word OK to confirm connectivity.",
        min_length=1,
        max_length=500,
    )


class LLMTestResponse(BaseModel):
    """Result of a live LLM provider connectivity probe."""

    ok: bool
    provider: str
    model: str
    latency_ms: int
    total_tokens: int
    reply_preview: str


class ExecuteTaskRequest(BaseModel):
    """Optional runtime overrides when launching autonomous task execution."""

    provider: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=120)
    require_verification_gate: bool | None = None
    max_agent_hops: int | None = Field(default=None, ge=1, le=50)
    max_revisions: int | None = Field(default=None, ge=0, le=5)


class AgentMessageResponse(BaseModel):
    """Serialized agent-to-agent delegation, handoff, or critique message."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    execution_id: UUID
    task_id: UUID
    from_agent_id: UUID | None
    to_agent_id: UUID | None
    from_codename: str
    to_codename: str
    message_type: str
    stage_name: str
    content: str
    payload: dict[str, Any]
    idempotency_key: str | None = None
    correlation_id: str | None = None
    delivery_status: str = "delivered"
    created_at: datetime


class ApprovalCheckpointResponse(BaseModel):
    """Serialized human-in-the-loop approval checkpoint."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    execution_id: UUID
    task_id: UUID
    checkpoint_key: str
    stage_name: str
    action_type: str
    title: str
    summary: str
    proposed_payload: dict[str, Any]
    status: Literal["pending", "approved", "rejected"]
    decision_note: str | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CheckpointDecisionRequest(BaseModel):
    """Operator decision payload for a pending approval checkpoint."""

    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=1000)
