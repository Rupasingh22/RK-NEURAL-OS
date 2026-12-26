"""Context-aware Memory Center and Knowledge Hub retrieval with token budgeting (Phase 6)."""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.memory import MemoryEntry

STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "are",
    "was",
    "were",
    "have",
    "has",
    "had",
    "will",
    "would",
    "into",
    "over",
    "your",
    "about",
    "using",
    "based",
    "their",
    "which",
    "also",
    "been",
    "more",
    "than",
    "then",
    "when",
    "what",
    "each",
    "such",
}


def estimate_tokens(text: str) -> int:
    """Fast conservative token estimate (~4 chars per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def tokenize_query(text: str) -> set[str]:
    """Extract normalized search tokens ignoring short words and stopwords."""
    raw = re.findall(r"[a-zA-Z0-9_]{3,}", text.lower())
    return {tok for tok in raw if tok not in STOPWORDS}


def score_memory(
    entry: MemoryEntry,
    query_tokens: set[str],
    task_id: UUID | None = None,
) -> float:
    """Compute relevance score boosting exact task scope, pinned entries, importance, and token overlap."""
    haystack_tokens = tokenize_query(f"{entry.memory_key} {entry.content} {entry.source}")
    overlap = len(query_tokens & haystack_tokens)
    score = float(overlap * 3)
    if task_id is not None and entry.task_id == task_id:
        score += 5.0
    if entry.scope == "shared":
        score += 1.5
    if entry.pinned:
        score += 4.0
    if entry.importance == "high":
        score += 2.5
    elif entry.importance == "medium":
        score += 1.0
    if entry.tier == "long_term":
        score += 0.75
    return score


def score_document(doc: Document, query_tokens: set[str]) -> float:
    """Compute relevance score over document title, filename, category, tags, and summary."""
    tags_text = " ".join(doc.tags or [])
    haystack_tokens = tokenize_query(
        f"{doc.title} {doc.file_name} {doc.category} {doc.summary} {tags_text}"
    )
    overlap = len(query_tokens & haystack_tokens)
    score = float(overlap * 3)
    title_tokens = tokenize_query(doc.title)
    score += float(len(query_tokens & title_tokens) * 2)
    return score


def summarize_context_for_budget(
    memories: list[dict[str, Any]],
    documents: list[dict[str, Any]],
    token_budget: int,
) -> dict[str, Any]:
    """Pack highest-ranked memories and documents strictly within token_budget."""
    used = 0
    kept_memories: list[dict[str, Any]] = []
    kept_documents: list[dict[str, Any]] = []
    for item in memories:
        cost = int(item.get("estimated_tokens") or estimate_tokens(item.get("content", "")))
        if used + cost > token_budget:
            continue
        used += cost
        kept_memories.append(item)
    for doc in documents:
        cost = int(doc.get("estimated_tokens") or estimate_tokens(doc.get("summary", "")))
        if used + cost > token_budget:
            continue
        used += cost
        kept_documents.append(doc)
    return {
        "memories": kept_memories,
        "documents": kept_documents,
        "token_budget": token_budget,
        "used_tokens": used,
        "truncated": (len(kept_memories) < len(memories)) or (len(kept_documents) < len(documents)),
    }


async def retrieve_relevant_context(
    session: AsyncSession,
    user_id: UUID,
    query_text: str,
    include_memories: bool = True,
    include_documents: bool = True,
    max_memories: int = 8,
    max_documents: int = 6,
    task_id: UUID | None = None,
    scopes: list[str] | None = None,
    token_budget: int | None = None,
) -> dict[str, Any]:
    """Retrieve top relevant user-scoped memory entries and document metadata."""
    query_tokens = tokenize_query(query_text)
    selected_memories: list[dict[str, Any]] = []
    selected_documents: list[dict[str, Any]] = []

    if include_memories:
        stmt = select(MemoryEntry).where(MemoryEntry.user_id == user_id)
        if scopes:
            stmt = stmt.where(MemoryEntry.scope.in_(scopes))
        entries = list((await session.execute(stmt)).scalars().all())
        ranked = sorted(
            entries,
            key=lambda e: (score_memory(e, query_tokens, task_id=task_id), e.created_at),
            reverse=True,
        )
        for entry in ranked[:max_memories]:
            toks = estimate_tokens(f"{entry.memory_key}: {entry.content}")
            selected_memories.append(
                {
                    "id": str(entry.id),
                    "task_id": str(entry.task_id) if entry.task_id else None,
                    "tier": entry.tier,
                    "scope": entry.scope or "global",
                    "version": int(entry.version or 1),
                    "memory_key": entry.memory_key,
                    "content": entry.content,
                    "importance": entry.importance,
                    "pinned": entry.pinned,
                    "source": entry.source,
                    "relevance_score": round(score_memory(entry, query_tokens, task_id=task_id), 2),
                    "estimated_tokens": toks,
                }
            )

    if include_documents:
        stmt = select(Document).where(Document.user_id == user_id)
        docs = list((await session.execute(stmt)).scalars().all())
        ranked_docs = sorted(
            docs,
            key=lambda d: (score_document(d, query_tokens), d.updated_at),
            reverse=True,
        )
        for doc in ranked_docs[:max_documents]:
            toks = estimate_tokens(f"{doc.title}: {doc.summary}")
            selected_documents.append(
                {
                    "id": str(doc.id),
                    "title": doc.title,
                    "file_name": doc.file_name,
                    "category": doc.category,
                    "summary": doc.summary,
                    "tags": list(doc.tags or []),
                    "indexed_chunks": doc.indexed_chunks,
                    "relevance_score": round(score_document(doc, query_tokens), 2),
                    "estimated_tokens": toks,
                }
            )

    if token_budget is not None:
        return summarize_context_for_budget(selected_memories, selected_documents, token_budget)

    return {
        "memories": selected_memories,
        "documents": selected_documents,
    }
