"""Agent and AgentConfiguration schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ToolAccessSchema(BaseModel):
    """Boolean capability permissions for an agent."""

    knowledge_search: bool = True
    memory_read_write: bool = True
    code_sandbox: bool = False
    external_connectors: bool = False


class AgentConfigurationResponse(BaseModel):
    """Serialized agent configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    model_slot: str
    temperature: float
    max_tokens: int
    concurrency_limit: int
    tool_access: dict[str, bool]
    updated_at: datetime


class AgentConfigurationUpdate(BaseModel):
    """Partial update payload for agent configuration."""

    model_slot: str | None = Field(default=None, min_length=1, max_length=120)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=256, le=65536)
    concurrency_limit: int | None = Field(default=None, ge=1, le=50)
    tool_access: ToolAccessSchema | None = None


class AgentStatusUpdate(BaseModel):
    """Update payload for agent enabled state and operational status."""

    enabled: bool
    status: Literal["active", "idle", "standby"] | None = None


class AgentResponse(BaseModel):
    """Serialized agent profile with configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role_key: str
    codename: str
    name: str
    role_title: str
    description: str
    status: Literal["active", "idle", "standby"]
    enabled: bool
    capabilities: list[str]
    configuration: AgentConfigurationResponse | None = None
    created_at: datetime
    updated_at: datetime
