"""MemoryEntry schemas including Phase 6 scoping, versioning, search, and lifecycle."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

MemoryTierType = Literal["short_term", "long_term"]
MemoryImportanceType = Literal["low", "medium", "high"]
MemoryScopeType = Literal["global", "task", "shared"]


class MemoryCreateRequest(BaseModel):
    """Payload to create a memory entry."""

    tier: MemoryTierType
    memory_key: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1, max_length=10000)
    source: str = Field(default="Operator Console", min_length=1, max_length=120)
    importance: MemoryImportanceType = "medium"
    pinned: bool = False
    ttl_label: str = Field(default="Persistent", min_length=1, max_length=60)
    task_id: UUID | None = None
    scope: MemoryScopeType = "global"
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class MemoryUpsertRequest(MemoryCreateRequest):
    """Conflict-safe versioned upsert keyed by (user_id, tier, memory_key)."""

    expected_version: int | None = Field(default=None, ge=1)


class MemoryUpdateRequest(BaseModel):
    """Partial update payload for a memory entry."""

    memory_key: str | None = Field(default=None, min_length=1, max_length=160)
    content: str | None = Field(default=None, min_length=1, max_length=10000)
    importance: MemoryImportanceType | None = None
    pinned: bool | None = None
    ttl_label: str | None = Field(default=None, min_length=1, max_length=60)
    scope: MemoryScopeType | None = None
    metadata_json: dict[str, Any] | None = None
    expected_version: int | None = Field(default=None, ge=1)


class MemorySearchRequest(BaseModel):
    """Semantic/relevance memory retrieval request with optional token budget."""

    query: str = Field(min_length=1, max_length=1000)
    task_id: UUID | None = None
    scopes: list[MemoryScopeType] | None = None
    limit: int = Field(default=10, ge=1, le=50)
    token_budget: int = Field(default=2000, ge=100, le=32000)


class MemorySearchItem(BaseModel):
    """Ranked memory search result with relevance and token estimate."""

    id: str
    tier: str
    scope: str
    memory_key: str
    content: str
    importance: str
    pinned: bool
    source: str
    version: int
    task_id: str | None = None
    relevance_score: float
    estimated_tokens: int


class MemorySearchResponse(BaseModel):
    """Token-budget-aware memory search response."""

    query: str
    token_budget: int
    used_tokens: int
    items: list[MemorySearchItem]


class MemoryPurgeRequest(BaseModel):
    """Controlled lifecycle cleanup request for unpinned temporary memory."""

    tier: MemoryTierType = "short_term"
    task_id: UUID | None = None


class MemoryPurgeResponse(BaseModel):
    """Number of unpinned entries removed."""

    deleted_count: int


class MemoryResponse(BaseModel):
    """Serialized memory entry."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    task_id: UUID | None = None
    tier: MemoryTierType
    scope: str = "global"
    version: int = 1
    memory_key: str
    content: str
    source: str
    importance: MemoryImportanceType
    pinned: bool
    ttl_label: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
