"""Phase 8 API endpoints: RAG ingestion, chunks, hybrid search, context packing, and AI evaluation."""

import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.db.session import get_db
from app.engine.rag import UPLOAD_TEMP_DIR, sanitize_upload_filename
from app.models.user import User
from app.schemas.rag import (
    DocumentChunkResponse,
    DocumentIngestResponse,
    DocumentIngestTextRequest,
    EvalCaseCreateRequest,
    EvalCaseResponse,
    EvalDatasetCreateRequest,
    EvalDatasetResponse,
    EvalRunRequest,
    EvalRunResponse,
    RagContextRequest,
    RagContextResponse,
    RagSearchRequest,
    RagSearchResponse,
    RagStatusResponse,
)
from app.services.rag_service import EvalService, RagService

rag_router = APIRouter(prefix="/rag", tags=["Phase 8 RAG"])
ingest_router = APIRouter(prefix="/documents", tags=["Documents"])
eval_router = APIRouter(prefix="/eval", tags=["Phase 8 AI Evaluation"])


@rag_router.get(
    "/status",
    response_model=RagStatusResponse,
    summary="Probe active PostgreSQL pgvector status, embedding provider, and chunk stats",
)
async def get_rag_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RagStatusResponse:
    return await RagService(db).get_status(current_user)


@rag_router.get(
    "/collections",
    response_model=list[str],
    summary="List knowledge collections for the authenticated user",
)
async def list_rag_collections(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[str]:
    return await RagService(db).list_collections(current_user)


@ingest_router.post(
    "/upload",
    response_model=DocumentIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and index a document file (PDF, DOCX, TXT, MD, CSV, JSON) via multipart form",
)
async def upload_document_file(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    category: str = Form(default="Specifications"),
    collection_name: str = Form(default="General"),
    tags: str = Form(default=""),
    chunk_size: int = Form(default=900, ge=200, le=3000),
    chunk_overlap: int = Form(default=120, ge=0, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentIngestResponse:
    if not file.filename:
        raise AppError("Uploaded file must include a filename")
    safe_name = sanitize_upload_filename(file.filename)
    max_bytes = get_settings().max_upload_bytes
    UPLOAD_TEMP_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = UPLOAD_TEMP_DIR / f"{uuid4().hex}_{safe_name}"
    hasher = hashlib.sha256()
    total_bytes = 0
    cleanup_by_bg = False

    try:
        with tmp_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)  # 1 MB streaming chunks
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise AppError(
                        f"Uploaded file exceeds maximum size limit ({max_bytes} bytes)"
                    )
                hasher.update(chunk)
                out.write(chunk)

        if total_bytes == 0:
            raise AppError("Uploaded file is empty")

        allowed_categories = {"Architecture", "Research", "Specifications", "Runbooks", "Datasets"}
        safe_category = category if category in allowed_categories else "Specifications"
        clean_title = (
            title.strip()
            or safe_name.rsplit(".", 1)[0].replace("-", " ").replace("_", " ").strip()
            or safe_name
        )
        tag_list = [t.strip().lower() for t in tags.split(",") if t.strip()]

        resp, cleanup_by_bg = await RagService(db).ingest_from_path(
            user=current_user,
            title=clean_title[:200],
            raw_filename=safe_name,
            file_path=tmp_path,
            size_bytes=total_bytes,
            content_hash=hasher.hexdigest(),
            category=safe_category,
            collection_name=collection_name.strip()[:100] or "General",
            tags=tag_list,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        return resp
    finally:
        if not cleanup_by_bg:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass


@ingest_router.post(
    "/ingest",
    response_model=DocumentIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest document text with SHA-256 duplicate detection, chunking, and optional embeddings",
)
async def ingest_document_text(
    payload: DocumentIngestTextRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentIngestResponse:
    return await RagService(db).ingest_bytes(
        user=current_user,
        title=payload.title,
        raw_filename=payload.file_name,
        raw_bytes=payload.content.encode("utf-8"),
        category=payload.category,
        collection_name=payload.collection_name,
        tags=payload.tags,
        chunk_size=payload.chunk_size,
        chunk_overlap=payload.chunk_overlap,
    )


@ingest_router.post(
    "/{document_id}/reindex",
    response_model=DocumentIngestResponse,
    summary="Re-chunk and re-index an existing document (increments version)",
)
async def reindex_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentIngestResponse:
    return await RagService(db).reindex_document(current_user, document_id)


@ingest_router.get(
    "/{document_id}/chunks",
    response_model=list[DocumentChunkResponse],
    summary="List persisted chunks and embedding metadata for a document",
)
async def list_document_chunks(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentChunkResponse]:
    return await RagService(db).list_chunks(current_user, document_id)


@rag_router.post(
    "/search",
    response_model=RagSearchResponse,
    summary="Hybrid/keyword/semantic RAG search with metadata filters and citations",
)
async def rag_search(
    payload: RagSearchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RagSearchResponse:
    return await RagService(db).search(current_user, payload)


@rag_router.post(
    "/context",
    response_model=RagContextResponse,
    summary="Combined Phase 6 memory + Phase 8 chunk retrieval within strict token budget",
)
async def rag_context(
    payload: RagContextRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RagContextResponse:
    return await RagService(db).build_context(current_user, payload)


@eval_router.post(
    "/datasets",
    response_model=EvalDatasetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an evaluation dataset",
)
async def create_eval_dataset(
    payload: EvalDatasetCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalDatasetResponse:
    return await EvalService(db).create_dataset(current_user, payload)


@eval_router.get(
    "/datasets",
    response_model=list[EvalDatasetResponse],
    summary="List evaluation datasets for the authenticated user",
)
async def list_eval_datasets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EvalDatasetResponse]:
    return await EvalService(db).list_datasets(current_user)


@eval_router.delete(
    "/datasets/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an evaluation dataset and its cases/runs",
)
async def delete_eval_dataset(
    dataset_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await EvalService(db).delete_dataset(current_user, dataset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@eval_router.post(
    "/datasets/{dataset_id}/cases",
    response_model=EvalCaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a deterministic evaluation test case",
)
async def add_eval_case(
    dataset_id: UUID,
    payload: EvalCaseCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalCaseResponse:
    return await EvalService(db).add_case(current_user, dataset_id, payload)


@eval_router.get(
    "/datasets/{dataset_id}/cases",
    response_model=list[EvalCaseResponse],
    summary="List test cases in an evaluation dataset",
)
async def list_eval_cases(
    dataset_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EvalCaseResponse]:
    return await EvalService(db).list_cases(current_user, dataset_id)


@eval_router.post(
    "/datasets/{dataset_id}/run",
    response_model=EvalRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Run deterministic evaluation over all cases in a dataset",
)
async def run_eval_dataset(
    dataset_id: UUID,
    payload: EvalRunRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EvalRunResponse:
    return await EvalService(db).run_dataset(current_user, dataset_id, payload)


@eval_router.get(
    "/runs",
    response_model=list[EvalRunResponse],
    summary="List persisted evaluation runs",
)
async def list_eval_runs(
    dataset_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EvalRunResponse]:
    return await EvalService(db).list_runs(current_user, dataset_id=dataset_id)
