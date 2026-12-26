"""Pydantic schemas for Phase 4 AI conversations, messages, and prompt presets."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SystemPromptPreset(BaseModel):
    """Built-in structured system prompt preset for AI Workspace."""

    id: str
    name: str
    description: str
    system_prompt: str
    default_temperature: float = 0.7


class AIMessageResponse(BaseModel):
    """Persisted message turn inside a conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: Literal["system", "user", "assistant"]
    content: str
    provider: str | None = None
    model: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    status: str
    error_message: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class AIConversationCreate(BaseModel):
    """Payload to start a new AI conversation."""

    title: str | None = Field(default=None, max_length=255)
    preset_id: str | None = Field(default="general_assistant", max_length=60)
    provider: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=120)
    system_prompt: str | None = Field(default=None, max_length=8000)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=4096, ge=128, le=65536)
    task_id: UUID | None = None


class AIConversationUpdate(BaseModel):
    """Payload to update conversation settings or title."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    preset_id: str | None = Field(default=None, max_length=60)
    provider: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=120)
    system_prompt: str | None = Field(default=None, max_length=8000)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=128, le=65536)


class AIConversationResponse(BaseModel):
    """Summary representation of a persisted AI conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    task_id: UUID | None = None
    title: str
    preset_id: str | None = None
    provider: str
    model: str
    system_prompt: str
    temperature: float
    max_tokens: int
    total_tokens: int
    message_count: int
    created_at: datetime
    updated_at: datetime


class AIConversationDetailResponse(AIConversationResponse):
    """Conversation with full ordered message history."""

    messages: list[AIMessageResponse] = Field(default_factory=list)


class SendMessageRequest(BaseModel):
    """Payload to send a user prompt into an AI conversation."""

    content: str = Field(min_length=1, max_length=32000)
    provider: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=120)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=128, le=65536)
    max_context_messages: int = Field(default=20, ge=2, le=100)
    use_rag: bool = False
    collection_name: str | None = Field(default=None, max_length=100)
    rag_top_k: int = Field(default=4, ge=1, le=10)
    rag_token_budget: int = Field(default=1500, ge=200, le=8000)


class SendMessageResponse(BaseModel):
    """Non-streaming response returning both persisted user and assistant turns."""

    conversation: AIConversationResponse
    user_message: AIMessageResponse
    assistant_message: AIMessageResponse
