"""Phase 8 schemas for RAG ingestion, chunks, hybrid search, and AI evaluation."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RagStatusResponse(BaseModel):
    vector_backend: str
    pgvector_available: bool
    pgvector_installed: bool
    pgvector_version: str | None = None
    pgvector_note: str
    embedding_provider: str
    embedding_model: str | None = None
    embedding_configured: bool
    supported_formats: list[str]
    max_ingest_bytes: int
    total_documents: int = 0
    indexed_documents: int = 0
    total_chunks: int = 0
    embedded_chunks: int = 0


class DocumentIngestTextRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    file_name: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    category: Literal[
        "Architecture", "Research", "Specifications", "Runbooks", "Datasets"
    ] = "Specifications"
    collection_name: str = Field(default="General", min_length=1, max_length=100)
    tags: list[str] = Field(default_factory=list)
    chunk_size: int = Field(default=900, ge=200, le=3000)
    chunk_overlap: int = Field(default=120, ge=0, le=500)


class DocumentChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    chunk_index: int
    content: str
    token_count: int
    char_start: int
    char_end: int
    section_title: str | None = None
    metadata_json: dict[str, Any]
    has_embedding: bool = False
    embedding_model: str | None = None
    embedding_dim: int | None = None
    created_at: datetime


class DocumentIngestResponse(BaseModel):
    document_id: UUID
    title: str
    file_name: str
    category: str
    collection_name: str
    version: int
    content_hash: str
    duplicate_detected: bool
    indexing_status: str
    indexing_error: str | None = None
    chunk_count: int
    embedded_chunk_count: int
    embedding_model: str | None = None
    vector_backend: str


class RagSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    mode: Literal["hybrid", "keyword", "semantic"] = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)
    collection_name: str | None = None
    category: str | None = None
    tags: list[str] = Field(default_factory=list)
    document_ids: list[UUID] = Field(default_factory=list)


class RagCitationResult(BaseModel):
    chunk_id: UUID
    document_id: UUID
    document_title: str
    file_name: str
    category: str
    collection_name: str
    chunk_index: int
    section_title: str | None = None
    snippet: str
    score: float
    keyword_score: float
    semantic_score: float | None = None
    token_count: int


class RagSearchResponse(BaseModel):
    query: str
    requested_mode: str
    search_mode_used: str
    vector_backend: str
    latency_ms: float
    total_chunks_scanned: int
    results: list[RagCitationResult]
    signals: dict[str, Any]


class RagContextRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    token_budget: int = Field(default=1500, ge=100, le=16000)
    max_memories: int = Field(default=6, ge=0, le=20)
    max_chunks: int = Field(default=6, ge=0, le=20)
    task_id: UUID | None = None
    collection_name: str | None = None


class RagContextResponse(BaseModel):
    query: str
    search_mode_used: str
    token_budget: int
    used_tokens: int
    truncated: bool
    memories: list[dict[str, Any]]
    citations: list[RagCitationResult]


class EvalDatasetCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=1000)


class EvalDatasetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    name: str
    description: str
    created_at: datetime
    updated_at: datetime


class EvalCaseCreateRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    expected_keywords: list[str] = Field(default_factory=list)
    expected_doc_ids: list[str] = Field(default_factory=list)
    ground_truth_answer: str = Field(default="", max_length=4000)


class EvalCaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dataset_id: UUID
    question: str
    expected_keywords: list[str]
    expected_doc_ids: list[str]
    ground_truth_answer: str
    created_at: datetime


class EvalRunRequest(BaseModel):
    mode: Literal["hybrid", "keyword", "semantic"] = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)


class EvalRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dataset_id: UUID
    mode: str
    top_k: int
    total_cases: int
    avg_precision: float
    avg_recall: float
    avg_relevance: float
    avg_faithfulness: float
    avg_citation_accuracy: float
    avg_latency_ms: float
    vector_backend: str
    results_json: list[dict[str, Any]]
    created_at: datetime
