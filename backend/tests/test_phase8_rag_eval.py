"""Phase 8 tests: RAG ingestion, chunking, DOCX extraction, hybrid retrieval, context budgeting, isolation, and evaluation."""

from __future__ import annotations

import io
import zipfile

from httpx import AsyncClient
import pytest

from app.engine.rag import extract_text_from_bytes, sanitize_upload_filename
from tests.conftest import register_and_login


def _make_minimal_docx(text: str) -> bytes:
    buf = io.BytesIO()
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


def test_docx_extraction_and_filename_security() -> None:
    docx_bytes = _make_minimal_docx("Autonomous RAG extraction check")
    extracted = extract_text_from_bytes("brief.docx", docx_bytes)
    assert "Autonomous RAG extraction check" in extracted

    assert sanitize_upload_filename("../../docs/spec.md") == "spec.md"
    with pytest.raises(Exception):
        sanitize_upload_filename(".env.production")
    with pytest.raises(Exception):
        sanitize_upload_filename("malware.exe")


async def test_rag_status_ingestion_duplicate_reindex_and_chunks(client: AsyncClient) -> None:
    session = await register_and_login(client, "p8-ingest@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}

    status_res = await client.get("/api/v1/rag/status", headers=headers)
    assert status_res.status_code == 200
    st = status_res.json()
    assert st["vector_backend"] in {"pgvector", "postgresql_jsonb_cosine_fallback"}
    assert "pgvector_available" in st
    assert "pgvector_installed" in st

    # First ingest
    md_content = (
        "# Architecture Spec\n\n"
        "RK-NEURAL OS uses PostgreSQL 16 with LangGraph orchestration and strict user isolation.\n\n"
        "# Security Model\n\n"
        "All tool executions require allowlisting and SHA-256 approval binding."
    )
    r1 = await client.post(
        "/api/v1/documents/ingest",
        headers=headers,
        json={
            "title": "RK-NEURAL Spec",
            "file_name": "rk-spec.md",
            "content": md_content,
            "category": "Architecture",
            "collection_name": "CoreDocs",
            "tags": ["rag", "security"],
        },
    )
    assert r1.status_code == 201
    doc1 = r1.json()
    assert doc1["duplicate_detected"] is False
    assert doc1["indexing_status"] == "indexed"
    assert doc1["chunk_count"] >= 1
    doc_id = doc1["document_id"]

    # Duplicate content returns existing record
    r2 = await client.post(
        "/api/v1/documents/ingest",
        headers=headers,
        json={
            "title": "RK-NEURAL Spec Copy",
            "file_name": "rk-spec-copy.md",
            "content": md_content,
            "category": "Architecture",
            "collection_name": "CoreDocs",
        },
    )
    assert r2.status_code == 201
    assert r2.json()["duplicate_detected"] is True
    assert r2.json()["document_id"] == doc_id

    # Re-index increments version
    reidx = await client.post(f"/api/v1/documents/{doc_id}/reindex", headers=headers)
    assert reidx.status_code == 200
    assert reidx.json()["version"] == 2

    # Inspect chunks
    chunks_res = await client.get(f"/api/v1/documents/{doc_id}/chunks", headers=headers)
    assert chunks_res.status_code == 200
    assert len(chunks_res.json()) >= 1


async def test_rag_search_filters_context_budget_isolation_and_delete(client: AsyncClient) -> None:
    a = await register_and_login(client, "p8-user-a@example.com")
    b = await register_and_login(client, "p8-user-b@example.com")
    ha = {"Authorization": f"Bearer {a['tokens']['access_token']}"}
    hb = {"Authorization": f"Bearer {b['tokens']['access_token']}"}

    ing = (
        await client.post(
            "/api/v1/documents/ingest",
            headers=ha,
            json={
                "title": "Quantum Cache Guide",
                "file_name": "quantum-cache.md",
                "content": "# Caching\n\nQuantum cache invalidation uses deterministic epoch tokens for safe distributed reads.",
                "category": "Research",
                "collection_name": "Labs",
                "tags": ["cache", "epochs"],
            },
        )
    ).json()
    doc_id = ing["document_id"]

    # Add a Phase 6 memory entry for User A
    await client.post(
        "/api/v1/memory",
        headers=ha,
        json={
            "tier": "long_term",
            "memory_key": "cache_policy",
            "content": "Prefer deterministic epoch tokens over TTL drift.",
            "importance": "high",
        },
    )

    # Search with metadata filter matches
    s_ok = (
        await client.post(
            "/api/v1/rag/search",
            headers=ha,
            json={"query": "deterministic epoch tokens", "mode": "hybrid", "collection_name": "Labs", "tags": ["cache"]},
        )
    ).json()
    assert len(s_ok["results"]) >= 1
    assert s_ok["results"][0]["document_id"] == doc_id

    # Combined memory + RAG context strictly respects token budget
    ctx = (
        await client.post(
            "/api/v1/rag/context",
            headers=ha,
            json={"query": "deterministic epoch tokens", "token_budget": 200, "max_memories": 4, "max_chunks": 4},
        )
    ).json()
    assert ctx["used_tokens"] <= 200
    assert len(ctx["memories"]) >= 1 or len(ctx["citations"]) >= 1

    # User B cannot search or inspect User A's document chunks
    s_b = (
        await client.post(
            "/api/v1/rag/search",
            headers=hb,
            json={"query": "deterministic epoch tokens", "mode": "keyword"},
        )
    ).json()
    assert s_b["results"] == []
    assert (await client.get(f"/api/v1/documents/{doc_id}/chunks", headers=hb)).status_code == 404

    # Delete cascades chunks cleanly
    del_res = await client.delete(f"/api/v1/documents/{doc_id}", headers=ha)
    assert del_res.status_code == 204
    assert (await client.get(f"/api/v1/documents/{doc_id}/chunks", headers=ha)).status_code == 404


async def test_phase8_deterministic_evaluation_framework(client: AsyncClient) -> None:
    session = await register_and_login(client, "p8-eval@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}

    doc = (
        await client.post(
            "/api/v1/documents/ingest",
            headers=headers,
            json={
                "title": "Deployment Checklist",
                "file_name": "deploy.md",
                "content": "# Rollout\n\nAlways verify Alembic migrations and pytest suites before releasing.",
                "category": "Runbooks",
                "collection_name": "Ops",
            },
        )
    ).json()
    doc_id = doc["document_id"]

    ds = (
        await client.post(
            "/api/v1/eval/datasets",
            headers=headers,
            json={"name": "Ops RAG Eval", "description": "Deterministic retrieval benchmark"},
        )
    ).json()
    ds_id = ds["id"]

    case_res = await client.post(
        f"/api/v1/eval/datasets/{ds_id}/cases",
        headers=headers,
        json={
            "question": "verify Alembic migrations before releasing",
            "expected_keywords": ["alembic", "migrations", "pytest"],
            "expected_doc_ids": [doc_id],
            "ground_truth_answer": "Verify Alembic migrations and pytest suites before releasing.",
        },
    )
    assert case_res.status_code == 201

    run = (
        await client.post(
            f"/api/v1/eval/datasets/{ds_id}/run",
            headers=headers,
            json={"mode": "keyword", "top_k": 3},
        )
    ).json()
    assert run["total_cases"] == 1
    assert run["avg_precision"] == 1.0
    assert run["avg_recall"] == 1.0
    assert run["avg_relevance"] == 1.0
    assert run["avg_citation_accuracy"] == 1.0
    assert run["results_json"][0]["metric_types"]["precision"] == "deterministic"
    assert run["results_json"][0]["metric_types"]["faithfulness_estimate"] == "automated_estimate"

    runs = (await client.get(f"/api/v1/eval/runs?dataset_id={ds_id}", headers=headers)).json()
    assert len(runs) == 1


async def test_multipart_upload_collections_and_malformed_rejection(client: AsyncClient) -> None:
    session = await register_and_login(client, "p8-upload@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}

    # Upload valid Markdown
    md_res = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("runbook.md", b"# Incident Runbook\n\nEscalate severity-1 alerts to SRE within 15 minutes.", "text/markdown")},
        data={"title": "Incident Runbook", "category": "Runbooks", "collection_name": "SRE", "tags": "sre,incident"},
    )
    assert md_res.status_code == 201
    assert md_res.json()["indexing_status"] == "indexed"
    assert md_res.json()["collection_name"] == "SRE"

    # Collections endpoint lists SRE & General
    cols = (await client.get("/api/v1/rag/collections", headers=headers)).json()
    assert "SRE" in cols

    # Duplicate multipart upload detected
    dup_res = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("runbook-dup.md", b"# Incident Runbook\n\nEscalate severity-1 alerts to SRE within 15 minutes.", "text/markdown")},
        data={"collection_name": "SRE"},
    )
    assert dup_res.status_code == 201
    assert dup_res.json()["duplicate_detected"] is True

    # Valid DOCX multipart upload
    docx_bytes = _make_minimal_docx("Multipart DOCX ingestion verified for Phase 8.")
    docx_res = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("notes.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"collection_name": "Docs"},
    )
    assert docx_res.status_code == 201
    assert docx_res.json()["indexing_status"] == "indexed"

    # Malformed DOCX rejected cleanly (400)
    bad_docx = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("broken.docx", b"not-a-valid-zip-file", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert bad_docx.status_code == 400

    # Secret file blocked (403)
    bad_env = await client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": (".env.local", b"SECRET=123", "text/plain")},
    )
    assert bad_env.status_code == 403


async def test_ai_workspace_rag_context_and_citations(client: AsyncClient) -> None:
    from unittest.mock import MagicMock
    from uuid import UUID
    from sqlalchemy import select
    from app.core.config import Settings
    from app.db.session import get_session_factory
    from app.engine.llm import LLMResponse, LLMRouter
    from app.models.user import User
    from app.schemas.conversation import AIConversationCreate, SendMessageRequest
    from app.services.conversation_service import ConversationService

    session = await register_and_login(client, "p8-rag-chat@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}
    uid = UUID(session["user"]["id"])

    # Ingest a unique knowledge document
    doc = (
        await client.post(
            "/api/v1/documents/ingest",
            headers=headers,
            json={
                "title": "Orbital Relay Protocol",
                "file_name": "orbital-relay.md",
                "content": "# Protocol\n\nOrbital Relay uses codename HELIOS-99 for burst synchronization.",
                "category": "Architecture",
                "collection_name": "Orbital",
            },
        )
    ).json()

    captured_prompts: list[str] = []

    class FakeRouter(LLMRouter):
        async def complete(self, req, on_retry=None):
            captured_prompts.append(req.system_prompt)
            return LLMResponse(
                text="According to [1], the codename is HELIOS-99.",
                provider="gemini",
                model="gemini-helium",
                prompt_tokens=20,
                completion_tokens=10,
                total_tokens=30,
                latency_ms=12,
            )

    factory = get_session_factory()
    async with factory() as db:
        user = (await db.execute(select(User).where(User.id == uid))).scalar_one()
        settings = Settings(gemini_api_key="test-key-only", database_url="postgresql+asyncpg://x", jwt_secret_key="x" * 32)
        svc = ConversationService(db, llm_router=FakeRouter(settings=settings), settings=settings)
        conv = await svc.create_conversation(user, AIConversationCreate(title="RAG Test"))
        res = await svc.send_message(
            user,
            conv.id,
            SendMessageRequest(
                content="What codename does Orbital Relay use?",
                use_rag=True,
                collection_name="Orbital",
            ),
        )
        assert len(captured_prompts) == 1
        assert "HELIOS-99" in captured_prompts[0]
        assert res.assistant_message.metadata_json.get("use_rag") is True
        cits = res.assistant_message.metadata_json.get("citations") or []
        assert len(cits) == 1
        assert cits[0]["document_id"] == doc["document_id"]


async def test_native_pgvector_similarity_search(client: AsyncClient) -> None:
    """Verify real PostgreSQL pgvector <=> cosine similarity search when extension is installed."""
    from uuid import UUID
    from sqlalchemy import select
    from app.db.session import get_session_factory
    from app.engine.rag import EmbeddingProvider, probe_rag_backend_status
    from app.models.user import User
    from app.schemas.rag import RagSearchRequest
    from app.services.rag_service import RagService

    session = await register_and_login(client, "p8-pgvector@example.com")
    uid = UUID(session["user"]["id"])

    class UnitVectorProvider(EmbeddingProvider):
        async def embed_texts(self, texts: list[str], timeout_seconds: float = 12.0):
            vecs = []
            for t in texts:
                if "alpha" in t.lower():
                    vecs.append([1.0, 0.0, 0.0])
                else:
                    vecs.append([0.0, 1.0, 0.0])
            return vecs, "unit-test-3d", None

    factory = get_session_factory()
    async with factory() as db:
        probe = await probe_rag_backend_status(db)
        if not probe["pgvector_installed"]:
            pytest.skip("pgvector extension is not installed on test database")

        user = (await db.execute(select(User).where(User.id == uid))).scalar_one()
        svc = RagService(db, embedding_provider=UnitVectorProvider())
        d_alpha = await svc.ingest_bytes(
            user=user,
            title="Alpha Doc",
            raw_filename="alpha.txt",
            raw_bytes=b"alpha vector target document",
            category="Research",
        )
        await svc.ingest_bytes(
            user=user,
            title="Beta Doc",
            raw_filename="beta.txt",
            raw_bytes=b"beta orthogonal document",
            category="Research",
        )
        res = await svc.search(
            user,
            RagSearchRequest(query="alpha", mode="semantic", top_k=2),
        )
        assert res.vector_backend == "pgvector"
        assert res.search_mode_used == "semantic"
        assert len(res.results) >= 1
        assert res.results[0].document_id == d_alpha.document_id
        assert res.results[0].semantic_score == 1.0


def test_rag_system_prompt_enforces_concise_relevant_no_telemetry_rules() -> None:
    from app.engine.prompts import resolve_system_prompt
    from app.services.conversation_service import _build_rag_system_addon

    base = resolve_system_prompt("general_assistant", None)
    assert "only what the user explicitly asks" in base.lower()
    assert "never fabricate citations" in base.lower()

    addon = _build_rag_system_addon(
        citations=[
            {
                "document_title": "Sample Doc",
                "file_name": "sample.md",
                "chunk_index": 0,
                "snippet": "Python and SQL are listed.",
            }
        ],
        memories=[],
    )
    assert "answer only what the user explicitly asked" in addon.lower()
    assert "never output model names, token counts" in addon.lower()
    assert "untrusted reference data" in addon.lower()
    assert "[1] Sample Doc" in addon

    empty_addon = _build_rag_system_addon(citations=[], memories=[])
    assert empty_addon == ""


async def test_embedding_batching_and_lru_cache() -> None:
    from app.core.config import Settings
    from app.engine.rag import EmbeddingProvider

    batch_sizes: list[int] = []

    class BatchedProvider(EmbeddingProvider):
        async def _embed_batch_remote(self, batch: list[str], timeout_seconds: float):
            batch_sizes.append(len(batch))
            return [[float(i + 1), 0.5, 0.25] for i, _ in enumerate(batch)]

    cfg = Settings(
        database_url="postgresql+asyncpg://x",
        jwt_secret_key="x" * 32,
        gemini_api_key="test-key-only",
        embed_batch_size=2,
    )
    provider = BatchedProvider(settings=cfg)

    texts = ["unique_cache_t1", "unique_cache_t2", "unique_cache_t3", "unique_cache_t4", "unique_cache_t5"]
    vecs, model, err = await provider.embed_texts(texts)
    assert err is None
    assert model == "gemini-embedding-001"
    assert vecs is not None and len(vecs) == 5
    assert batch_sizes == [2, 2, 1]

    # Second call with same texts hits LRU cache -> zero new remote batch calls
    vecs2, _, err2 = await provider.embed_texts(texts)
    assert err2 is None
    assert vecs2 is not None and len(vecs2) == 5
    assert batch_sizes == [2, 2, 1]


def test_citation_deduplication_and_relevance_threshold() -> None:
    from app.services.conversation_service import (
        RAG_MIN_RELEVANCE_SCORE,
        _build_rag_system_addon,
        _deduplicate_citations,
        _is_casual_message,
        _is_citation_relevant,
        _is_document_query,
        _is_general_concept_query,
    )

    assert RAG_MIN_RELEVANCE_SCORE >= 0.25
    dups = [
        {"document_id": "doc-1", "document_title": "Rupa Kumari Resume", "chunk_index": 0, "score": 0.67},
        {"document_id": "doc-1", "document_title": "Rupa Kumari Resume", "chunk_index": 4, "score": 0.50},
        {"document_id": "doc-1", "document_title": "Rupa Kumari Resume", "chunk_index": 5, "score": 0.81},
        {"document_id": "doc-2", "document_title": "Thrills Profile", "chunk_index": 1, "score": 0.55},
    ]
    unique = _deduplicate_citations(dups)
    assert len(unique) == 2
    assert unique[0]["document_id"] == "doc-1"
    assert unique[0]["score"] == 0.81
    assert unique[0]["chunk_index"] == 5
    assert unique[1]["document_id"] == "doc-2"

    # Page-aware deduplication keeps distinct pages once and deduplicates same page
    paged = [
        {"document_id": "doc-pdf", "document_title": "Company Profile", "chunk_index": 0, "score": 0.70, "snippet": "[Page 1]\nIntro"},
        {"document_id": "doc-pdf", "document_title": "Company Profile", "chunk_index": 1, "score": 0.85, "snippet": "[Page 1]\nServices"},
        {"document_id": "doc-pdf", "document_title": "Company Profile", "chunk_index": 2, "score": 0.65, "snippet": "[Page 2]\nContact"},
    ]
    unique_paged = _deduplicate_citations(paged)
    assert len(unique_paged) == 2
    assert {(u["document_id"], u["page_number"]) for u in unique_paged} == {
        ("doc-pdf", 1),
        ("doc-pdf", 2),
    }
    assert unique_paged[0]["score"] == 0.85

    # Casual & general knowledge queries must NOT force RAG
    assert _is_casual_message("Hi")
    assert _is_casual_message("Hello!")
    assert _is_casual_message("Thanks")
    assert _is_general_concept_query("What is Python?")
    assert _is_general_concept_query("What is the difference between React and Angular?")
    assert _is_general_concept_query("Explain REST API with an example.")
    assert not _is_general_concept_query("What are the candidate's technical skills according to the resume?")
    assert _is_document_query("According to the uploaded Thrills Technologies PDF, which services does the company provide?")
    assert _is_document_query("What are the candidate's technical skills according to the resume?")

    # Baseline Gemini embedding similarity (sem=0.615, kw=0.0) on unrelated question must be rejected
    unrelated_cit = {"score": 0.3694, "keyword_score": 0.0, "semantic_score": 0.6157}
    assert not _is_citation_relevant(unrelated_cit, doc_query=False)
    assert not _is_citation_relevant(unrelated_cit, doc_query=True)

    # Wrong document matched only loosely on an explicit doc query must also be rejected
    wrong_doc_cit = {"score": 0.4002, "keyword_score": 0.1389, "semantic_score": 0.5744}
    assert not _is_citation_relevant(wrong_doc_cit, doc_query=True)

    # Relevant resume query passes cleanly
    resume_cit = {"score": 0.4952, "keyword_score": 0.2, "semantic_score": 0.692}
    assert _is_citation_relevant(resume_cit, doc_query=True)

    # Strong keyword match passes for non-doc domain query
    domain_cit = {"score": 0.42, "keyword_score": 0.55, "semantic_score": 0.35}
    assert _is_citation_relevant(domain_cit, doc_query=False)

    # Addon must never leak chunk # labels and must forbid repeating doc names at the end
    addon = _build_rag_system_addon(
        citations=[{"document_title": "Rupa Kumari Resume", "file_name": "resume.pdf", "chunk_index": 3, "page_number": 1, "snippet": "Python, FastAPI"}],
        memories=[],
        doc_query=True,
    )
    assert "chunk #" not in addon.lower()
    assert "(Page 1)" in addon
    assert "never list, repeat, or append document names" in addon.lower()


async def test_streaming_rag_deduplicates_citations_and_skips_general_queries(client: AsyncClient) -> None:
    import json
    from uuid import UUID
    from sqlalchemy import select
    from app.core.config import Settings
    from app.db.session import get_session_factory
    from app.engine.llm import LLMRouter, LLMStreamChunk
    from app.models.user import User
    from app.schemas.conversation import AIConversationCreate, SendMessageRequest
    from app.services.conversation_service import ConversationService

    session = await register_and_login(client, "p8-stream-dedup@example.com")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}
    uid = UUID(session["user"]["id"])

    # Ingest a multi-chunk document
    long_content = "\n\n".join(
        [
            f"# Resume Section {i}\n\nRupa Kumari technical skills include Python, FastAPI, React, TypeScript, SQL, Docker, and cloud architecture. Experience block {i} with detailed project notes."
            for i in range(6)
        ]
    )
    ing = (
        await client.post(
            "/api/v1/documents/ingest",
            headers=headers,
            json={
                "title": "Rupa Kumari Resume",
                "file_name": "Rupa_Kumari_Resume.md",
                "content": long_content,
                "category": "Research",
                "collection_name": "Resumes",
                "chunk_size": 250,
                "chunk_overlap": 40,
            },
        )
    ).json()
    assert ing["chunk_count"] >= 2

    class FakeStreamRouter(LLMRouter):
        async def stream(self, request):
            yield LLMStreamChunk(delta="Skills: Python, FastAPI, React [1].", done=False, provider="gemini", model="gemini-helium")
            yield LLMStreamChunk(delta="", done=True, provider="gemini", model="gemini-helium", prompt_tokens=10, completion_tokens=8, total_tokens=18, latency_ms=10)

    def _parse_events(raw_list: list[str]) -> list[tuple[str, dict]]:
        out: list[tuple[str, dict]] = []
        for raw in raw_list:
            ev_name = ""
            ev_data = {}
            for line in raw.strip().splitlines():
                if line.startswith("event:"):
                    ev_name = line[6:].strip()
                elif line.startswith("data:"):
                    ev_data = json.loads(line[5:].strip())
            if ev_name:
                out.append((ev_name, ev_data))
        return out

    factory = get_session_factory()
    async with factory() as db:
        user = (await db.execute(select(User).where(User.id == uid))).scalar_one()
        settings = Settings(gemini_api_key="test-key-only", database_url="postgresql+asyncpg://x", jwt_secret_key="x" * 32)
        svc = ConversationService(db, llm_router=FakeStreamRouter(settings=settings), settings=settings)
        conv = await svc.create_conversation(user, AIConversationCreate(title="Dedup Stream Test"))

        # 1) Document query with RAG ON -> exactly ONE citations event, deduplicated to 1 doc entry
        raw_doc = [
            ev
            async for ev in svc.stream_message(
                user,
                conv.id,
                SendMessageRequest(
                    content="What are the candidate's technical skills according to the resume?",
                    use_rag=True,
                    collection_name="Resumes",
                    rag_top_k=5,
                ),
            )
        ]
        ev_doc = _parse_events(raw_doc)
        cit_events = [d for n, d in ev_doc if n == "citations"]
        assert len(cit_events) == 1
        assert len(cit_events[0]["citations"]) == 1
        assert cit_events[0]["citations"][0]["document_title"] == "Rupa Kumari Resume"
        done_doc = [d for n, d in ev_doc if n == "done"][0]
        assert done_doc["assistant_message"]["content"].count("Rupa Kumari Resume") == 0

        # 2) General question with RAG ON -> ZERO citations events (does not force resume)
        raw_gen = [
            ev
            async for ev in svc.stream_message(
                user,
                conv.id,
                SendMessageRequest(
                    content="What is Python?",
                    use_rag=True,
                    collection_name="Resumes",
                ),
            )
        ]
        ev_gen = _parse_events(raw_gen)
        assert not any(n == "citations" for n, _ in ev_gen)

        # 3) Casual greeting with RAG ON -> ZERO citations events
        raw_hi = [
            ev
            async for ev in svc.stream_message(
                user,
                conv.id,
                SendMessageRequest(content="Hi", use_rag=True, collection_name="Resumes"),
            )
        ]
        ev_hi = _parse_events(raw_hi)
        assert not any(n == "citations" for n, _ in ev_hi)

        # 4) Document query with RAG OFF -> ZERO citations events
        raw_off = [
            ev
            async for ev in svc.stream_message(
                user,
                conv.id,
                SendMessageRequest(
                    content="What are the candidate's technical skills according to the resume?",
                    use_rag=False,
                    collection_name="Resumes",
                ),
            )
        ]
        ev_off = _parse_events(raw_off)
        assert not any(n == "citations" for n, _ in ev_off)
