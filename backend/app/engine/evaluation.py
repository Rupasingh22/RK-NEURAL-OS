"""Phase 8 deterministic AI & RAG evaluation metrics engine.

Clearly distinguishes:
- Objective deterministic metrics (precision@k, recall@k, keyword relevance, citation accuracy)
- Automated groundedness/faithfulness estimates (token-overlap groundedness check)
"""

from __future__ import annotations

import re
from typing import Any

from app.engine.context import tokenize_query

NEGATION_TOKENS = {"not", "never", "no", "cannot", "invalid", "disabled", "failed", "false"}


def compute_precision_recall(
    retrieved_doc_ids: list[str],
    expected_doc_ids: list[str],
) -> tuple[float, float]:
    """Compute exact deterministic precision@k and recall@k over unique document IDs."""
    retrieved_set = set(retrieved_doc_ids)
    expected_set = set(expected_doc_ids)
    if not retrieved_set and not expected_set:
        return 1.0, 1.0
    if not retrieved_set:
        return 0.0, 0.0
    if not expected_set:
        return 1.0, 1.0
    hits = len(retrieved_set & expected_set)
    precision = hits / len(retrieved_set)
    recall = hits / len(expected_set)
    return round(precision, 4), round(recall, 4)


def compute_keyword_relevance(
    retrieved_texts: list[str],
    expected_keywords: list[str],
) -> float:
    """Deterministic fraction of expected keywords present in retrieved context."""
    cleaned_kw = [k.strip().lower() for k in expected_keywords if k.strip()]
    if not cleaned_kw:
        return 1.0
    combined = " ".join(retrieved_texts).lower()
    hits = sum(1 for kw in cleaned_kw if kw in combined)
    return round(hits / len(cleaned_kw), 4)


def compute_groundedness_estimate(
    answer_text: str,
    context_texts: list[str],
) -> float:
    """Automated estimate of answer token coverage grounded in retrieved context."""
    ans_tokens = tokenize_query(answer_text)
    if not ans_tokens:
        return 1.0
    ctx_tokens: set[str] = set()
    for text in context_texts:
        ctx_tokens |= tokenize_query(text)
    if not ctx_tokens:
        return 0.0
    supported = len(ans_tokens & ctx_tokens)
    return round(supported / len(ans_tokens), 4)


def compute_citation_accuracy(
    cited_doc_ids: list[str],
    retrieved_doc_ids: list[str],
) -> float:
    """Deterministic fraction of cited doc IDs that exist in the retrieved result set."""
    if not cited_doc_ids:
        return 0.0 if retrieved_doc_ids else 1.0
    valid = set(retrieved_doc_ids)
    hits = sum(1 for cid in cited_doc_ids if cid in valid)
    return round(hits / len(cited_doc_ids), 4)


def detect_uncertainty_and_contradiction(
    scores: list[float],
    retrieved_texts: list[str],
) -> dict[str, Any]:
    """Surface transparent low-confidence and potential negation-polarity signals."""
    top_score = max(scores) if scores else 0.0
    uncertainty = top_score < 0.25
    neg_count = 0
    pos_count = 0
    for txt in retrieved_texts:
        toks = set(re.findall(r"[a-z]+", txt.lower()))
        if toks & NEGATION_TOKENS:
            neg_count += 1
        else:
            pos_count += 1
    contradiction_signal = neg_count > 0 and pos_count > 0 and len(retrieved_texts) >= 2
    return {
        "top_score": round(top_score, 4),
        "uncertainty_flag": uncertainty,
        "contradiction_signal": contradiction_signal,
        "evidence_chunks_checked": len(retrieved_texts),
    }
