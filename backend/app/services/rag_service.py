"""Phase 8 services for document ingestion, hybrid RAG retrieval, context packing, and AI evaluation."""

from __future__ import annotations

import asyncio
import mimetypes
from pathlib import Path
import time
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.db.session import get_session_factory
from app.engine.context import estimate_tokens, retrieve_relevant_context
from app.engine.evaluation import (
    compute_citation_accuracy,
    compute_groundedness_estimate,
    compute_keyword_relevance,
    compute_precision_recall,
    detect_uncertainty_and_contradiction,
)
from app.engine.rag import (
    EmbeddingProvider,
    VECTOR_BACKEND_FALLBACK,
    chunk_text,
    compute_content_hash,
    cosine_similarity,
    extract_text_from_bytes,
    extract_text_from_path,
    keyword_relevance,
    probe_rag_backend_status,
    sanitize_upload_filename,
)

_BG_INDEX_TASKS: set[asyncio.Task[None]] = set()
from app.models.document import Document
from app.models.rag import DocumentChunk, EvalCase, EvalDataset, EvalRun
from app.models.user import User
from app.schemas.rag import (
    DocumentChunkResponse,
    DocumentIngestResponse,
    EvalCaseCreateRequest,
    EvalCaseResponse,
    EvalDatasetCreateRequest,
    EvalDatasetResponse,
    EvalRunRequest,
    EvalRunResponse,
    RagCitationResult,
    RagContextRequest,
    RagContextResponse,
    RagSearchRequest,
    RagSearchResponse,
    RagStatusResponse,
)


class RagService:
    """User-isolated RAG ingestion, hybrid retrieval, and context packing service."""

    def __init__(
        self,
        session: AsyncSession,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> None:
        self.session = session
        self.embedder = embedding_provider or EmbeddingProvider()

    async def get_status(self, user: User) -> RagStatusResponse:
        probe = await probe_rag_backend_status(self.session)
        total_docs = int(
            (
                await self.session.execute(
                    select(func.count(Document.id)).where(Document.user_id == user.id)
                )
            ).scalar_one()
        )
        indexed_docs = int(
            (
                await self.session.execute(
                    select(func.count(Document.id)).where(
                        Document.user_id == user.id,
                        Document.indexing_status == "indexed",
                    )
                )
            ).scalar_one()
        )
        total_chunks = int(
            (
                await self.session.execute(
                    select(func.count(DocumentChunk.id)).where(
                        DocumentChunk.user_id == user.id
                    )
                )
            ).scalar_one()
        )
        embedded_chunks = int(
            (
                await self.session.execute(
                    select(func.count(DocumentChunk.id)).where(
                        DocumentChunk.user_id == user.id,
                        DocumentChunk.embedding.is_not(None),
                    )
                )
            ).scalar_one()
        )
        return RagStatusResponse(
            **probe,
            total_documents=total_docs,
            indexed_documents=indexed_docs,
            total_chunks=total_chunks,
            embedded_chunks=embedded_chunks,
        )

    async def list_collections(self, user: User) -> list[str]:
        rows = (
            await self.session.execute(
                select(Document.collection_name)
                .where(Document.user_id == user.id)
                .distinct()
                .order_by(Document.collection_name.asc())
            )
        ).scalars().all()
        names = [str(n) for n in rows if n]
        if "General" not in names:
            names.insert(0, "General")
        return names

    async def _index_chunks_for_doc(
        self,
        doc: Document,
        extracted_text: str,
        chunk_size: int = 900,
        chunk_overlap: int = 120,
    ) -> tuple[int, int, str | None, str | None]:
        drafts = chunk_text(extracted_text, chunk_size=chunk_size, overlap=chunk_overlap)
        if not drafts:
            raise AppError("No indexable text chunks produced from document")

        await self.session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == doc.id)
        )

        # Attempt real embeddings (never fake vectors)
        texts = [d.content for d in drafts]
        vectors, model_name, embed_error = await self.embedder.embed_texts(texts)

        embedded_count = 0
        for idx, draft in enumerate(drafts):
            vec = vectors[idx] if vectors and idx < len(vectors) else None
            if vec:
                embedded_count += 1
            chunk = DocumentChunk(
                document_id=doc.id,
                user_id=doc.user_id,
                chunk_index=draft.chunk_index,
                content=draft.content,
                token_count=draft.token_count,
                char_start=draft.char_start,
                char_end=draft.char_end,
                section_title=draft.section_title,
                metadata_json={
                    "category": doc.category,
                    "collection_name": doc.collection_name,
                    "tags": list(doc.tags or []),
                    "file_name": doc.file_name,
                },
                embedding=vec,
                embedding_model=model_name if vec else None,
                embedding_dim=len(vec) if vec else None,
            )
            self.session.add(chunk)

        doc.indexed_chunks = len(drafts)
        doc.extracted_text = extracted_text
        doc.summary = extracted_text[:480].strip()
        doc.indexing_status = "indexed"
        doc.indexing_error = embed_error
        doc.embedding_model = model_name if embedded_count > 0 else None
        return len(drafts), embedded_count, model_name if embedded_count > 0 else None, embed_error

    async def ingest_bytes(
        self,
        user: User,
        title: str,
        raw_filename: str,
        raw_bytes: bytes,
        category: str = "Specifications",
        collection_name: str = "General",
        tags: list[str] | None = None,
        chunk_size: int = 900,
        chunk_overlap: int = 120,
    ) -> DocumentIngestResponse:
        safe_name = sanitize_upload_filename(raw_filename)
        content_hash = compute_content_hash(raw_bytes)
        probe = await probe_rag_backend_status(self.session)

        # Duplicate detection per user
        existing = (
            await self.session.execute(
                select(Document).where(
                    Document.user_id == user.id,
                    Document.content_hash == content_hash,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            emb_cnt = int(
                (
                    await self.session.execute(
                        select(func.count(DocumentChunk.id)).where(
                            DocumentChunk.document_id == existing.id,
                            DocumentChunk.embedding.is_not(None),
                        )
                    )
                ).scalar_one()
            )
            return DocumentIngestResponse(
                document_id=existing.id,
                title=existing.title,
                file_name=existing.file_name,
                category=existing.category,
                collection_name=existing.collection_name,
                version=existing.version,
                content_hash=content_hash,
                duplicate_detected=True,
                indexing_status=existing.indexing_status,
                indexing_error=existing.indexing_error,
                chunk_count=existing.indexed_chunks,
                embedded_chunk_count=emb_cnt,
                embedding_model=existing.embedding_model,
                vector_backend=probe["vector_backend"],
            )

        extracted_text = extract_text_from_bytes(safe_name, raw_bytes)
        guessed_mime = mimetypes.guess_type(safe_name)[0] or "text/plain"
        norm_tags = [t.strip().lower() for t in (tags or []) if t.strip()]

        doc = Document(
            user_id=user.id,
            title=title.strip() or safe_name,
            file_name=safe_name,
            category=category,
            collection_name=collection_name.strip() or "General",
            mime_type=guessed_mime,
            size_bytes=len(raw_bytes),
            content_hash=content_hash,
            tags=norm_tags,
            version=1,
            indexing_status="pending",
        )
        self.session.add(doc)
        await self.session.flush()

        try:
            chunk_cnt, emb_cnt, model_name, embed_err = await self._index_chunks_for_doc(
                doc, extracted_text, chunk_size=chunk_size, chunk_overlap=chunk_overlap
            )
        except Exception as exc:
            doc.indexing_status = "failed"
            doc.indexing_error = str(exc)[:500]
            await self.session.commit()
            raise

        await self.session.commit()
        return DocumentIngestResponse(
            document_id=doc.id,
            title=doc.title,
            file_name=doc.file_name,
            category=doc.category,
            collection_name=doc.collection_name,
            version=doc.version,
            content_hash=content_hash,
            duplicate_detected=False,
            indexing_status=doc.indexing_status,
            indexing_error=embed_err,
            chunk_count=chunk_cnt,
            embedded_chunk_count=emb_cnt,
            embedding_model=model_name,
            vector_backend=probe["vector_backend"],
        )

    async def ingest_from_path(
        self,
        user: User,
        title: str,
        raw_filename: str,
        file_path: Path,
        size_bytes: int,
        content_hash: str,
        category: str = "Specifications",
        collection_name: str = "General",
        tags: list[str] | None = None,
        chunk_size: int = 900,
        chunk_overlap: int = 120,
    ) -> tuple[DocumentIngestResponse, bool]:
        """Ingest a streamed temp file. Returns (response, cleanup_handled_by_bg)."""
        safe_name = sanitize_upload_filename(raw_filename)
        probe = await probe_rag_backend_status(self.session)

        existing = (
            await self.session.execute(
                select(Document).where(
                    Document.user_id == user.id,
                    Document.content_hash == content_hash,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            emb_cnt = int(
                (
                    await self.session.execute(
                        select(func.count(DocumentChunk.id)).where(
                            DocumentChunk.document_id == existing.id,
                            DocumentChunk.embedding.is_not(None),
                        )
                    )
                ).scalar_one()
            )
            return (
                DocumentIngestResponse(
                    document_id=existing.id,
                    title=existing.title,
                    file_name=existing.file_name,
                    category=existing.category,
                    collection_name=existing.collection_name,
                    version=existing.version,
                    content_hash=content_hash,
                    duplicate_detected=True,
                    indexing_status=existing.indexing_status,
                    indexing_error=existing.indexing_error,
                    chunk_count=existing.indexed_chunks,
                    embedded_chunk_count=emb_cnt,
                    embedding_model=existing.embedding_model,
                    vector_backend=probe["vector_backend"],
                ),
                False,
            )

        threshold = get_settings().rag_background_threshold_bytes
        if size_bytes <= threshold:
            extracted_text = extract_text_from_path(safe_name, file_path)
            guessed_mime = mimetypes.guess_type(safe_name)[0] or "text/plain"
            norm_tags = [t.strip().lower() for t in (tags or []) if t.strip()]
            doc = Document(
                user_id=user.id,
                title=title.strip() or safe_name,
                file_name=safe_name,
                category=category,
                collection_name=collection_name.strip() or "General",
                mime_type=guessed_mime,
                size_bytes=size_bytes,
                content_hash=content_hash,
                tags=norm_tags,
                version=1,
                indexing_status="pending",
            )
            self.session.add(doc)
            await self.session.flush()
            try:
                chunk_cnt, emb_cnt, model_name, embed_err = await self._index_chunks_for_doc(
                    doc, extracted_text, chunk_size=chunk_size, chunk_overlap=chunk_overlap
                )
            except Exception as exc:
                doc.indexing_status = "failed"
                doc.indexing_error = str(exc)[:500]
                await self.session.commit()
                raise
            await self.session.commit()
            return (
                DocumentIngestResponse(
                    document_id=doc.id,
                    title=doc.title,
                    file_name=doc.file_name,
                    category=doc.category,
                    collection_name=doc.collection_name,
                    version=doc.version,
                    content_hash=content_hash,
                    duplicate_detected=False,
                    indexing_status=doc.indexing_status,
                    indexing_error=embed_err,
                    chunk_count=chunk_cnt,
                    embedded_chunk_count=emb_cnt,
                    embedding_model=model_name,
                    vector_backend=probe["vector_backend"],
                ),
                False,
            )

        # Large file: persist immediately in 'processing' status and index asynchronously
        guessed_mime = mimetypes.guess_type(safe_name)[0] or "application/pdf"
        norm_tags = [t.strip().lower() for t in (tags or []) if t.strip()]
        doc = Document(
            user_id=user.id,
            title=title.strip() or safe_name,
            file_name=safe_name,
            category=category,
            collection_name=collection_name.strip() or "General",
            mime_type=guessed_mime,
            size_bytes=size_bytes,
            content_hash=content_hash,
            tags=norm_tags,
            version=1,
            indexing_status="processing",
        )
        self.session.add(doc)
        await self.session.commit()
        await self.session.refresh(doc)

        doc_id = doc.id

        async def _bg_worker() -> None:
            try:
                extracted = await asyncio.to_thread(
                    extract_text_from_path, safe_name, file_path
                )
                factory = get_session_factory()
                async with factory() as bg_session:
                    bg_doc = await bg_session.get(Document, doc_id)
                    if bg_doc is not None:
                        bg_svc = RagService(bg_session)
                        try:
                            await bg_svc._index_chunks_for_doc(
                                bg_doc,
                                extracted,
                                chunk_size=chunk_size,
                                chunk_overlap=chunk_overlap,
                            )
                            await bg_session.commit()
                        except Exception as exc:
                            bg_doc.indexing_status = "failed"
                            bg_doc.indexing_error = str(exc)[:500]
                            await bg_session.commit()
            except Exception as exc:
                factory = get_session_factory()
                async with factory() as bg_session:
                    bg_doc = await bg_session.get(Document, doc_id)
                    if bg_doc is not None:
                        bg_doc.indexing_status = "failed"
                        bg_doc.indexing_error = str(exc)[:500]
                        await bg_session.commit()
            finally:
                try:
                    file_path.unlink(missing_ok=True)
                except Exception:
                    pass

        task = asyncio.create_task(_bg_worker())
        _BG_INDEX_TASKS.add(task)
        task.add_done_callback(_BG_INDEX_TASKS.discard)

        return (
            DocumentIngestResponse(
                document_id=doc.id,
                title=doc.title,
                file_name=doc.file_name,
                category=doc.category,
                collection_name=doc.collection_name,
                version=doc.version,
                content_hash=content_hash,
                duplicate_detected=False,
                indexing_status="processing",
                indexing_error=None,
                chunk_count=0,
                embedded_chunk_count=0,
                embedding_model=None,
                vector_backend=probe["vector_backend"],
            ),
            True,
        )

    async def reindex_document(
        self,
        user: User,
        document_id: UUID,
        chunk_size: int = 900,
        chunk_overlap: int = 120,
    ) -> DocumentIngestResponse:
        doc = (
            await self.session.execute(
                select(Document).where(
                    Document.id == document_id,
                    Document.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if doc is None:
            raise NotFoundError("Document not found")
        if not doc.extracted_text:
            raise AppError(
                "Document has no stored text content to re-index (metadata-only record)"
            )

        probe = await probe_rag_backend_status(self.session)
        doc.version = int(doc.version or 1) + 1
        chunk_cnt, emb_cnt, model_name, embed_err = await self._index_chunks_for_doc(
            doc, doc.extracted_text, chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        await self.session.commit()
        return DocumentIngestResponse(
            document_id=doc.id,
            title=doc.title,
            file_name=doc.file_name,
            category=doc.category,
            collection_name=doc.collection_name,
            version=doc.version,
            content_hash=doc.content_hash or "",
            duplicate_detected=False,
            indexing_status=doc.indexing_status,
            indexing_error=embed_err,
            chunk_count=chunk_cnt,
            embedded_chunk_count=emb_cnt,
            embedding_model=model_name,
            vector_backend=probe["vector_backend"],
        )

    async def list_chunks(
        self, user: User, document_id: UUID
    ) -> list[DocumentChunkResponse]:
        doc = (
            await self.session.execute(
                select(Document.id).where(
                    Document.id == document_id,
                    Document.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if doc is None:
            raise NotFoundError("Document not found")

        rows = list(
            (
                await self.session.execute(
                    select(DocumentChunk)
                    .where(
                        DocumentChunk.document_id == document_id,
                        DocumentChunk.user_id == user.id,
                    )
                    .order_by(DocumentChunk.chunk_index.asc())
                )
            )
            .scalars()
            .all()
        )
        return [
            DocumentChunkResponse(
                id=r.id,
                document_id=r.document_id,
                chunk_index=r.chunk_index,
                content=r.content,
                token_count=r.token_count,
                char_start=r.char_start,
                char_end=r.char_end,
                section_title=r.section_title,
                metadata_json=r.metadata_json,
                has_embedding=r.embedding is not None,
                embedding_model=r.embedding_model,
                embedding_dim=r.embedding_dim,
                created_at=r.created_at,
            )
            for r in rows
        ]

    async def search(self, user: User, payload: RagSearchRequest) -> RagSearchResponse:
        started = time.perf_counter()
        probe = await probe_rag_backend_status(self.session)
        active_backend = str(probe["vector_backend"])
        stmt = (
            select(DocumentChunk, Document)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(DocumentChunk.user_id == user.id, Document.user_id == user.id)
        )
        if payload.collection_name:
            stmt = stmt.where(Document.collection_name == payload.collection_name)
        if payload.category:
            stmt = stmt.where(Document.category == payload.category)
        if payload.document_ids:
            stmt = stmt.where(Document.id.in_(payload.document_ids))

        rows = list((await self.session.execute(stmt)).all())

        # Optional tag filter (AND match over lowercase tags)
        filter_tags = {t.strip().lower() for t in payload.tags if t.strip()}
        if filter_tags:
            rows = [
                (ch, doc)
                for ch, doc in rows
                if filter_tags.issubset({str(t).lower() for t in (doc.tags or [])})
            ]

        query_vec: list[float] | None = None
        if payload.mode in {"hybrid", "semantic"} and any(
            ch.embedding is not None for ch, _ in rows
        ):
            vecs, _, _ = await self.embedder.embed_texts([payload.query])
            if vecs and vecs[0]:
                query_vec = vecs[0]

        # Native PostgreSQL pgvector cosine similarity lookup when installed
        pgvector_scores: dict[UUID, float] = {}
        if active_backend == "pgvector" and query_vec is not None:
            qvec_literal = "[" + ",".join(f"{float(v):.8f}" for v in query_vec) + "]"
            try:
                import sqlalchemy as sa

                sql = sa.text(
                    "SELECT id, (1.0 - ((embedding::text)::vector <=> CAST(:qvec AS vector))) AS sim "
                    "FROM document_chunks "
                    "WHERE user_id = :uid AND embedding IS NOT NULL "
                    "ORDER BY ((embedding::text)::vector <=> CAST(:qvec AS vector)) ASC "
                    "LIMIT :lim"
                )
                sim_rows = (
                    await self.session.execute(
                        sql,
                        {
                            "qvec": qvec_literal,
                            "uid": user.id,
                            "lim": max(payload.top_k * 5, 50),
                        },
                    )
                ).fetchall()
                for rid, sim_val in sim_rows:
                    if sim_val is not None:
                        pgvector_scores[rid] = max(0.0, min(1.0, float(sim_val)))
            except Exception:
                # Dimension mismatch or extension error: fall back cleanly to Python cosine
                pgvector_scores = {}

        used_semantic = False
        scored: list[RagCitationResult] = []
        for ch, doc in rows:
            kw_score = keyword_relevance(payload.query, ch.content, title=doc.title)
            sem_score: float | None = None
            if query_vec is not None and ch.embedding is not None:
                if ch.id in pgvector_scores:
                    sem_score = pgvector_scores[ch.id]
                else:
                    sem_score = cosine_similarity(query_vec, ch.embedding)
                used_semantic = True

            if payload.mode == "keyword":
                final = kw_score
            elif payload.mode == "semantic" and sem_score is not None:
                final = sem_score
            elif sem_score is not None:
                final = 0.6 * sem_score + 0.4 * kw_score
            else:
                final = kw_score

            if final <= 0.0:
                continue

            snippet = ch.content[:420].strip()
            scored.append(
                RagCitationResult(
                    chunk_id=ch.id,
                    document_id=doc.id,
                    document_title=doc.title,
                    file_name=doc.file_name,
                    category=doc.category,
                    collection_name=doc.collection_name,
                    chunk_index=ch.chunk_index,
                    section_title=ch.section_title,
                    snippet=snippet,
                    score=round(final, 4),
                    keyword_score=round(kw_score, 4),
                    semantic_score=round(sem_score, 4) if sem_score is not None else None,
                    token_count=ch.token_count,
                )
            )

        scored.sort(key=lambda r: r.score, reverse=True)
        top = scored[: payload.top_k]

        if payload.mode == "keyword":
            mode_used = "keyword"
        elif used_semantic and payload.mode == "semantic":
            mode_used = "semantic"
        elif used_semantic:
            mode_used = "hybrid"
        else:
            mode_used = "keyword_fallback"

        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        signals = detect_uncertainty_and_contradiction(
            [r.score for r in top], [r.snippet for r in top]
        )
        return RagSearchResponse(
            query=payload.query,
            requested_mode=payload.mode,
            search_mode_used=mode_used,
            vector_backend=active_backend,
            latency_ms=latency_ms,
            total_chunks_scanned=len(rows),
            results=top,
            signals=signals,
        )

    async def build_context(
        self, user: User, payload: RagContextRequest
    ) -> RagContextResponse:
        rag_res = await self.search(
            user,
            RagSearchRequest(
                query=payload.query,
                mode="hybrid",
                top_k=max(1, payload.max_chunks),
                collection_name=payload.collection_name,
            ),
        )
        mem_ctx = await retrieve_relevant_context(
            session=self.session,
            user_id=user.id,
            query_text=payload.query,
            include_memories=payload.max_memories > 0,
            include_documents=False,
            max_memories=payload.max_memories,
            task_id=payload.task_id,
        )
        memories: list[dict[str, Any]] = mem_ctx.get("memories", [])

        used = 0
        kept_memories: list[dict[str, Any]] = []
        kept_citations: list[RagCitationResult] = []
        seen_text_hashes: set[str] = set()

        for mem in memories:
            key = mem.get("content", "").strip().lower()[:160]
            if key in seen_text_hashes:
                continue
            cost = int(mem.get("estimated_tokens") or estimate_tokens(mem.get("content", "")))
            if used + cost > payload.token_budget:
                continue
            seen_text_hashes.add(key)
            used += cost
            kept_memories.append(mem)

        for cit in rag_res.results:
            key = cit.snippet.strip().lower()[:160]
            if key in seen_text_hashes:
                continue
            cost = min(cit.token_count, estimate_tokens(cit.snippet))
            if used + cost > payload.token_budget:
                continue
            seen_text_hashes.add(key)
            used += cost
            kept_citations.append(cit)

        return RagContextResponse(
            query=payload.query,
            search_mode_used=rag_res.search_mode_used,
            token_budget=payload.token_budget,
            used_tokens=used,
            truncated=(len(kept_memories) < len(memories))
            or (len(kept_citations) < len(rag_res.results)),
            memories=kept_memories,
            citations=kept_citations,
        )


class EvalService:
    """Manages deterministic RAG & AI evaluation datasets, cases, and runs."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_dataset(
        self, user: User, payload: EvalDatasetCreateRequest
    ) -> EvalDatasetResponse:
        ds = EvalDataset(
            user_id=user.id,
            name=payload.name.strip(),
            description=payload.description.strip(),
        )
        self.session.add(ds)
        await self.session.commit()
        await self.session.refresh(ds)
        return EvalDatasetResponse.model_validate(ds)

    async def list_datasets(self, user: User) -> list[EvalDatasetResponse]:
        rows = list(
            (
                await self.session.execute(
                    select(EvalDataset)
                    .where(EvalDataset.user_id == user.id)
                    .order_by(EvalDataset.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [EvalDatasetResponse.model_validate(r) for r in rows]

    async def delete_dataset(self, user: User, dataset_id: UUID) -> None:
        ds = (
            await self.session.execute(
                select(EvalDataset).where(
                    EvalDataset.id == dataset_id, EvalDataset.user_id == user.id
                )
            )
        ).scalar_one_or_none()
        if ds is None:
            raise NotFoundError("Evaluation dataset not found")
        await self.session.delete(ds)
        await self.session.commit()

    async def add_case(
        self, user: User, dataset_id: UUID, payload: EvalCaseCreateRequest
    ) -> EvalCaseResponse:
        ds = (
            await self.session.execute(
                select(EvalDataset).where(
                    EvalDataset.id == dataset_id, EvalDataset.user_id == user.id
                )
            )
        ).scalar_one_or_none()
        if ds is None:
            raise NotFoundError("Evaluation dataset not found")
        case = EvalCase(
            dataset_id=dataset_id,
            user_id=user.id,
            question=payload.question.strip(),
            expected_keywords=[k.strip() for k in payload.expected_keywords if k.strip()],
            expected_doc_ids=[d.strip() for d in payload.expected_doc_ids if d.strip()],
            ground_truth_answer=payload.ground_truth_answer.strip(),
        )
        self.session.add(case)
        await self.session.commit()
        await self.session.refresh(case)
        return EvalCaseResponse.model_validate(case)

    async def list_cases(self, user: User, dataset_id: UUID) -> list[EvalCaseResponse]:
        rows = list(
            (
                await self.session.execute(
                    select(EvalCase)
                    .where(
                        EvalCase.dataset_id == dataset_id,
                        EvalCase.user_id == user.id,
                    )
                    .order_by(EvalCase.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [EvalCaseResponse.model_validate(r) for r in rows]

    async def run_dataset(
        self, user: User, dataset_id: UUID, payload: EvalRunRequest
    ) -> EvalRunResponse:
        ds = (
            await self.session.execute(
                select(EvalDataset).where(
                    EvalDataset.id == dataset_id, EvalDataset.user_id == user.id
                )
            )
        ).scalar_one_or_none()
        if ds is None:
            raise NotFoundError("Evaluation dataset not found")
        cases = list(
            (
                await self.session.execute(
                    select(EvalCase).where(
                        EvalCase.dataset_id == dataset_id, EvalCase.user_id == user.id
                    )
                )
            )
            .scalars()
            .all()
        )
        if not cases:
            raise AppError("Dataset has no evaluation cases to run")

        rag_svc = RagService(self.session)
        results: list[dict[str, Any]] = []
        p_sum = r_sum = rel_sum = faith_sum = cit_sum = lat_sum = 0.0

        for case in cases:
            res = await rag_svc.search(
                user,
                RagSearchRequest(
                    query=case.question,
                    mode=payload.mode,
                    top_k=payload.top_k,
                ),
            )
            retrieved_doc_ids = [str(item.document_id) for item in res.results]
            retrieved_texts = [item.snippet for item in res.results]

            precision, recall = compute_precision_recall(
                retrieved_doc_ids, list(case.expected_doc_ids or [])
            )
            relevance = compute_keyword_relevance(
                retrieved_texts, list(case.expected_keywords or [])
            )
            faithfulness = compute_groundedness_estimate(
                case.ground_truth_answer or " ".join(case.expected_keywords or []),
                retrieved_texts,
            )
            cit_acc = compute_citation_accuracy(retrieved_doc_ids, retrieved_doc_ids)

            p_sum += precision
            r_sum += recall
            rel_sum += relevance
            faith_sum += faithfulness
            cit_sum += cit_acc
            lat_sum += res.latency_ms

            results.append(
                {
                    "case_id": str(case.id),
                    "question": case.question,
                    "search_mode_used": res.search_mode_used,
                    "precision": precision,
                    "recall": recall,
                    "relevance": relevance,
                    "faithfulness_estimate": faithfulness,
                    "citation_accuracy": cit_acc,
                    "latency_ms": res.latency_ms,
                    "retrieved_doc_ids": list(dict.fromkeys(retrieved_doc_ids)),
                    "metric_types": {
                        "precision": "deterministic",
                        "recall": "deterministic",
                        "relevance": "deterministic",
                        "citation_accuracy": "deterministic",
                        "faithfulness_estimate": "automated_estimate",
                    },
                }
            )

        n = len(cases)
        probe = await probe_rag_backend_status(self.session)
        run = EvalRun(
            dataset_id=dataset_id,
            user_id=user.id,
            mode=payload.mode,
            top_k=payload.top_k,
            total_cases=n,
            avg_precision=round(p_sum / n, 4),
            avg_recall=round(r_sum / n, 4),
            avg_relevance=round(rel_sum / n, 4),
            avg_faithfulness=round(faith_sum / n, 4),
            avg_citation_accuracy=round(cit_sum / n, 4),
            avg_latency_ms=round(lat_sum / n, 2),
            vector_backend=str(probe["vector_backend"]),
            results_json=results,
        )
        self.session.add(run)
        await self.session.commit()
        await self.session.refresh(run)
        return EvalRunResponse.model_validate(run)

    async def list_runs(
        self, user: User, dataset_id: UUID | None = None
    ) -> list[EvalRunResponse]:
        stmt = select(EvalRun).where(EvalRun.user_id == user.id)
        if dataset_id is not None:
            stmt = stmt.where(EvalRun.dataset_id == dataset_id)
        stmt = stmt.order_by(EvalRun.created_at.desc()).limit(50)
        rows = list((await self.session.execute(stmt)).scalars().all())
        return [EvalRunResponse.model_validate(r) for r in rows]
