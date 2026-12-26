"""Phase 7 schemas for allowlisted tools and approval-bound execution steps."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ToolDescriptorResponse(BaseModel):
    """Metadata describing an allowlisted Phase 7 tool."""

    name: str
    description: str
    risk_level: Literal["low", "medium", "high"]
    requires_approval: bool
    reversible: bool
    timeout_seconds: float
    example_input: dict[str, Any] = Field(default_factory=dict)


class ExecutionStepCreateRequest(BaseModel):
    """Propose a controlled execution step linked to a TaskExecution."""

    tool_name: str = Field(min_length=1, max_length=80)
    input_payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=120)
    max_attempts: int = Field(default=2, ge=1, le=5)


class ExecutionStepDecisionRequest(BaseModel):
    """Approve or reject a step bound to its exact SHA-256 action_hash."""

    decision: Literal["approve", "reject"]
    expected_action_hash: str = Field(min_length=16, max_length=64)
    note: str | None = Field(default=None, max_length=1000)


class ExecutionStepResponse(BaseModel):
    """Serialized controlled execution step."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    execution_id: UUID
    user_id: UUID
    step_order: int
    tool_name: str
    risk_level: str
    status: str
    input_payload: dict[str, Any]
    output_payload: dict[str, Any] | None = None
    error_message: str | None = None
    action_hash: str
    requires_approval: bool
    approved_at: datetime | None = None
    decision_note: str | None = None
    reversible: bool
    attempt_count: int
    max_attempts: int
    duration_ms: int | None = None
    idempotency_key: str | None = None
    created_at: datetime
    updated_at: datetime
