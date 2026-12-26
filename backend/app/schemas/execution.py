"""TaskExecution and ExecutionLog schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ExecutionLogResponse(BaseModel):
    """Serialized execution log entry."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    execution_id: UUID
    level: str
    component: str
    message: str
    detail: str | None
    created_at: datetime


class TaskExecutionResponse(BaseModel):
    """Serialized task execution history entry."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_id: UUID
    user_id: UUID
    agent_id: UUID | None
    status: str
    stage_name: str
    started_at: datetime | None
    completed_at: datetime | None
    duration_ms: int | None
    error_message: str | None
    provider: str | None = None
    model: str | None = None
    hop_count: int = 0
    retry_count: int = 0
    total_tokens: int = 0
    cancel_requested: bool = False
    current_node: str | None = None
    output_payload: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
