"""Document metadata schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DocumentCategoryType = Literal[
    "Architecture", "Research", "Specifications", "Runbooks", "Datasets"
]


class DocumentCreateRequest(BaseModel):
    """Payload to persist Knowledge Hub document metadata."""

    title: str = Field(min_length=1, max_length=200)
    file_name: str = Field(min_length=1, max_length=255)
    category: DocumentCategoryType = "Specifications"
    mime_type: str = Field(default="text/plain", max_length=120)
    size_bytes: int = Field(default=0, ge=0)
    indexed_chunks: int = Field(default=0, ge=0)
    summary: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list)


class DocumentResponse(BaseModel):
    """Serialized Knowledge Hub document metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    file_name: str
    category: str
    mime_type: str
    size_bytes: int
    indexed_chunks: int
    summary: str
    tags: list[str]
    collection_name: str = "General"
    content_hash: str | None = None
    indexing_status: str = "metadata_only"
    indexing_error: str | None = None
    version: int = 1
    embedding_model: str | None = None
    created_at: datetime
    updated_at: datetime
