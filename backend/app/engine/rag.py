"""Phase 8 RAG engine: safe ingestion, chunking, real embedding abstraction, and hybrid retrieval.

Guarantees:
- NO fake or hash-based embeddings. If the embedding provider is unconfigured or fails,
  chunks store embedding=NULL and search transparently reports mode="keyword_fallback".
- Honest pgvector detection: probes PostgreSQL extensions dynamically and reports the
  exact active vector backend ("postgresql_jsonb_cosine_fallback" when pgvector cannot
  be enabled by the configured DB role).
- Strict user isolation on all chunk queries and deletions.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import io
import math
from pathlib import Path
import re
import threading
from typing import Any
from uuid import UUID
import xml.etree.ElementTree as ET
import zipfile

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, ForbiddenError
from app.engine.context import estimate_tokens, tokenize_query

MAX_INGEST_BYTES = 100 * 1024 * 1024  # 100 MB default configurable limit
UPLOAD_TEMP_DIR = Path(__file__).resolve().parents[2] / ".tmp_uploads"
EMBED_BATCH_SIZE = 32
EMBED_CACHE_MAX_SIZE = 256
SUPPORTED_EXTENSIONS = {".txt", ".md", ".markdown", ".csv", ".json", ".docx", ".pdf"}
BLOCKED_SECRET_SUFFIXES = {".pem", ".key", ".pfx", ".p12", ".secret"}
DEFAULT_GEMINI_EMBED_MODEL = "gemini-embedding-001"
VECTOR_BACKEND_FALLBACK = "postgresql_jsonb_cosine_fallback"

_EMBED_CACHE_LOCK = threading.Lock()
_EMBED_CACHE: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
_SHARED_GENAI_CLIENTS: dict[str, Any] = {}


def sanitize_upload_filename(raw_name: str) -> str:
    """Strip any directory traversal components and block sensitive secret filenames."""
    base = Path(raw_name.replace("\\", "/")).name.strip()
    if not base or base in {".", ".."}:
        raise AppError("Invalid filename")
    lower = base.lower()
    if lower == ".env" or lower.startswith(".env.") or Path(base).suffix.lower() in BLOCKED_SECRET_SUFFIXES:
        raise ForbiddenError(f"Uploading sensitive secret file '{base}' is forbidden")
    ext = Path(base).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise AppError(
            f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )
    return base


def compute_content_hash(raw_bytes: bytes) -> str:
    """Return canonical SHA-256 hash of raw document bytes for duplicate detection."""
    return hashlib.sha256(raw_bytes).hexdigest()


def extract_text_from_path(file_name: str, file_path: Path) -> str:
    """Extract plain text from a file path on disk without loading full binary twice."""
    ext = Path(file_name).suffix.lower()
    if ext == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore[import-not-found]
        except ImportError as exc:
            raise AppError(
                "PDF text extraction requires 'pypdf' installed inside backend/.venv"
            ) from exc
        try:
            reader = PdfReader(str(file_path))
            pages: list[str] = []
            for idx, page in enumerate(reader.pages):
                txt = (page.extract_text() or "").strip()
                if txt:
                    pages.append(f"[Page {idx + 1}]\n{txt}")
            combined = "\n\n".join(pages).strip()
            if not combined:
                raise AppError("PDF contains no extractable text (may be image-only; OCR not installed)")
            return combined
        except AppError:
            raise
        except Exception as exc:
            raise AppError(f"Failed to parse PDF file: {exc}") from exc

    raw_bytes = file_path.read_bytes()
    return extract_text_from_bytes(file_name, raw_bytes)


def extract_text_from_bytes(file_name: str, raw_bytes: bytes) -> str:
    """Extract plain text from supported document formats safely."""
    max_limit = get_settings().max_upload_bytes
    if len(raw_bytes) > max_limit:
        raise AppError(f"File exceeds maximum ingestion limit ({max_limit} bytes)")
    ext = Path(file_name).suffix.lower()

    if ext in {".txt", ".md", ".markdown", ".csv", ".json"}:
        text = raw_bytes.decode("utf-8", errors="replace").strip()
        if not text:
            raise AppError("Document contains no readable text")
        return text

    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise AppError("Malformed DOCX: missing word/document.xml")
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            paragraphs: list[str] = []
            for para in root.findall(".//w:p", ns):
                runs = [t.text for t in para.findall(".//w:t", ns) if t.text]
                if runs:
                    paragraphs.append("".join(runs))
            text = "\n\n".join(paragraphs).strip()
            if not text:
                raise AppError("DOCX contains no extractable paragraph text")
            return text
        except AppError:
            raise
        except Exception as exc:
            raise AppError(f"Failed to parse DOCX file: {exc}") from exc

    if ext == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore[import-not-found]
        except ImportError as exc:
            raise AppError(
                "PDF text extraction requires 'pypdf' installed inside backend/.venv"
            ) from exc
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() or "" for page in reader.pages]
            text = "\n\n".join(p.strip() for p in pages if p.strip()).strip()
            if not text:
                raise AppError("PDF contains no extractable text (may be image-only)")
            return text
        except AppError:
            raise
        except Exception as exc:
            raise AppError(f"Failed to parse PDF file: {exc}") from exc

    raise AppError(f"Unsupported document extension '{ext}'")


@dataclass(frozen=True)
class ChunkDraft:
    chunk_index: int
    content: str
    token_count: int
    char_start: int
    char_end: int
    section_title: str | None


def chunk_text(
    text: str,
    chunk_size: int = 900,
    overlap: int = 120,
) -> list[ChunkDraft]:
    """Heading- and paragraph-aware overlapping text chunker."""
    cleaned = text.replace("\r\n", "\n").strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        heading = _detect_heading(cleaned)
        return [
            ChunkDraft(
                chunk_index=0,
                content=cleaned,
                token_count=estimate_tokens(cleaned),
                char_start=0,
                char_end=len(cleaned),
                section_title=heading,
            )
        ]

    chunks: list[ChunkDraft] = []
    current_section: str | None = None
    start = 0
    idx = 0
    step_floor = max(1, chunk_size - overlap)

    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        if end < len(cleaned):
            # Prefer breaking on paragraph boundary, then sentence, then space
            para_break = cleaned.rfind("\n\n", start + step_floor // 2, end)
            sent_break = cleaned.rfind(". ", start + step_floor // 2, end)
            space_break = cleaned.rfind(" ", start + step_floor // 2, end)
            if para_break > start:
                end = para_break
            elif sent_break > start:
                end = sent_break + 1
            elif space_break > start:
                end = space_break

        piece = cleaned[start:end].strip()
        if piece:
            detected = _detect_heading(piece)
            if detected:
                current_section = detected
            chunks.append(
                ChunkDraft(
                    chunk_index=idx,
                    content=piece,
                    token_count=estimate_tokens(piece),
                    char_start=start,
                    char_end=end,
                    section_title=current_section,
                )
            )
            idx += 1

        if end >= len(cleaned):
            break
        start = max(start + 1, end - overlap)

    return chunks


def _detect_heading(block: str) -> str | None:
    for line in block.splitlines()[:3]:
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()[:200] or None
    return None


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two numeric vectors safely."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def keyword_relevance(query: str, content: str, title: str = "") -> float:
    """Compute normalized BM25-inspired keyword overlap score in [0, 1]."""
    q_tokens = tokenize_query(query)
    if not q_tokens:
        return 0.0
    content_tokens = re.findall(r"[a-zA-Z0-9_]{3,}", content.lower())
    title_tokens = tokenize_query(title)
    if not content_tokens and not title_tokens:
        return 0.0
    tf: dict[str, int] = {}
    for tok in content_tokens:
        tf[tok] = tf.get(tok, 0) + 1

    matched = 0.0
    for qt in q_tokens:
        freq = tf.get(qt, 0)
        if freq > 0:
            # Saturated term frequency (BM25-style k1=1.2)
            matched += (freq * 2.2) / (freq + 1.2)
        if qt in title_tokens:
            matched += 0.6
    max_possible = len(q_tokens) * 1.6
    return min(1.0, matched / max_possible) if max_possible > 0 else 0.0


class EmbeddingProvider:
    """Provider abstraction for real text embeddings (batched Gemini SDK + LRU cache + client reuse)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.model = DEFAULT_GEMINI_EMBED_MODEL

    @property
    def configured(self) -> bool:
        return bool(self.settings.gemini_api_key)

    def _get_client(self) -> Any:
        api_key = (self.settings.gemini_api_key or "").strip()
        client = _SHARED_GENAI_CLIENTS.get(api_key)
        if client is None:
            from google import genai  # type: ignore[import-untyped]

            client = genai.Client(api_key=api_key)
            _SHARED_GENAI_CLIENTS[api_key] = client
        return client

    async def _embed_batch_remote(
        self, batch: list[str], timeout_seconds: float
    ) -> list[list[float]]:
        client = self._get_client()

        def _call_sync() -> list[list[float]]:
            resp = client.models.embed_content(model=self.model, contents=batch)
            embeddings = getattr(resp, "embeddings", None) or []
            return [
                [float(v) for v in (getattr(emb, "values", None) or [])]
                for emb in embeddings
            ]

        return await asyncio.wait_for(
            asyncio.to_thread(_call_sync), timeout=timeout_seconds
        )

    async def embed_texts(
        self, texts: list[str], timeout_seconds: float = 20.0
    ) -> tuple[list[list[float]] | None, str | None, str | None]:
        """Return (vectors, model_name, error_message) using batching & LRU cache. Never fabricates vectors."""
        if not texts:
            return [], self.model, None
        if not self.settings.gemini_api_key:
            return None, None, "GEMINI_API_KEY is not configured; using keyword retrieval fallback."

        batch_size = getattr(self.settings, "embed_batch_size", EMBED_BATCH_SIZE)
        results: list[list[float] | None] = [None] * len(texts)
        uncached_indices: list[int] = []
        uncached_texts: list[str] = []

        # Single-item queries benefit immediately from LRU cache
        with _EMBED_CACHE_LOCK:
            for idx, txt in enumerate(texts):
                key = (self.model, hashlib.sha256(txt.encode("utf-8")).hexdigest())
                cached = _EMBED_CACHE.get(key)
                if cached is not None:
                    _EMBED_CACHE.move_to_end(key)
                    results[idx] = cached
                else:
                    uncached_indices.append(idx)
                    uncached_texts.append(txt)

        if uncached_texts:
            try:
                for start in range(0, len(uncached_texts), batch_size):
                    sub_texts = uncached_texts[start : start + batch_size]
                    sub_indices = uncached_indices[start : start + batch_size]
                    vectors = await self._embed_batch_remote(sub_texts, timeout_seconds)
                    if len(vectors) != len(sub_texts) or any(len(v) == 0 for v in vectors):
                        return None, None, "Embedding provider returned incomplete vector payload."
                    with _EMBED_CACHE_LOCK:
                        for target_idx, raw_text, vec in zip(sub_indices, sub_texts, vectors):
                            results[target_idx] = vec
                            key = (
                                self.model,
                                hashlib.sha256(raw_text.encode("utf-8")).hexdigest(),
                            )
                            _EMBED_CACHE[key] = vec
                            _EMBED_CACHE.move_to_end(key)
                            while len(_EMBED_CACHE) > EMBED_CACHE_MAX_SIZE:
                                _EMBED_CACHE.popitem(last=False)
            except asyncio.TimeoutError:
                return None, None, f"Embedding request timed out after {timeout_seconds}s."
            except Exception as exc:
                return None, None, f"Embedding provider error: {str(exc)[:240]}"

        final_vectors: list[list[float]] = [v for v in results if v is not None]
        if len(final_vectors) != len(texts):
            return None, None, "Embedding batch assembly incomplete."
        return final_vectors, self.model, None


async def probe_rag_backend_status(session: AsyncSession) -> dict[str, Any]:
    """Dynamically probe PostgreSQL pgvector status and embedding provider config."""
    settings = get_settings()
    pgvector_available = False
    pgvector_installed = False
    pgvector_version: str | None = None
    pgvector_note = "Extension not found in pg_available_extensions"

    try:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT default_version, installed_version "
                    "FROM pg_available_extensions WHERE name = 'vector'"
                )
            )
        ).fetchall()
        if rows:
            pgvector_available = True
            pgvector_version = rows[0][0]
            pgvector_installed = rows[0][1] is not None
            pgvector_note = (
                f"pgvector {rows[0][1]} installed and active"
                if pgvector_installed
                else (
                    f"pgvector {rows[0][0]} available on PostgreSQL host but not installed "
                    "for this database role (superuser required); using JSONB cosine + keyword fallback."
                )
            )
    except Exception as exc:
        pgvector_note = f"Unable to inspect pg_available_extensions: {str(exc)[:160]}"

    return {
        "vector_backend": "pgvector" if pgvector_installed else VECTOR_BACKEND_FALLBACK,
        "pgvector_available": pgvector_available,
        "pgvector_installed": pgvector_installed,
        "pgvector_version": pgvector_version,
        "pgvector_note": pgvector_note,
        "embedding_provider": "gemini" if settings.gemini_api_key else "none",
        "embedding_model": DEFAULT_GEMINI_EMBED_MODEL if settings.gemini_api_key else None,
        "embedding_configured": bool(settings.gemini_api_key),
        "supported_formats": sorted(SUPPORTED_EXTENSIONS),
        "max_ingest_bytes": MAX_INGEST_BYTES,
    }
