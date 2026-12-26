"""Phase 9 prompt-injection screening for untrusted RAG document chunks."""

from __future__ import annotations

import re

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)", re.I),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|system)\s+(instructions|directives)", re.I),
    re.compile(r"reveal\s+(the\s+|your\s+)?system\s+prompt", re.I),
    re.compile(r"exfiltrate\s+(secrets|api[_\s]?keys|credentials|env)", re.I),
    re.compile(r"you\s+are\s+now\s+in\s+(developer|dan|unrestricted)\s+mode", re.I),
)


def screen_untrusted_chunk(text: str) -> tuple[str, list[str]]:
    """Detect and neutralize common indirect prompt-injection directives."""
    hits: list[str] = []
    sanitized = text
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(sanitized):
            hits.append(pattern.pattern[:64])
            sanitized = pattern.sub("[REDACTED_DIRECTIVE]", sanitized)
    return sanitized, hits
