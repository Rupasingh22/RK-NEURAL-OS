"""Task request and response schemas."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

TaskPriorityType = Literal["low", "normal", "high", "critical"]
TaskStatusType = Literal[
    "queued", "draft", "running", "completed", "failed", "cancelled"
]


class TaskCreateRequest(BaseModel):
    """Payload for persisting a new workspace task (no AI execution)."""

    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=4, max_length=10000)
    priority: TaskPriorityType = "normal"
    assigned_agent_id: UUID | None = None
    status: Literal["queued", "draft"] = "queued"


class TaskUpdateRequest(BaseModel):
    """Partial update payload for an existing task."""

    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, min_length=4, max_length=10000)
    priority: TaskPriorityType | None = None
    status: TaskStatusType | None = None
    assigned_agent_id: UUID | None = None
    stage_summary: str | None = Field(default=None, min_length=2, max_length=255)
    progress: int | None = Field(default=None, ge=0, le=100)


class TaskResponse(BaseModel):
    """Serialized task record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    assigned_agent_id: UUID | None
    title: str
    description: str
    priority: TaskPriorityType
    status: TaskStatusType
    stage_summary: str
    progress: int
    result_summary: str | None = None
    final_output: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
