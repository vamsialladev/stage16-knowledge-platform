"""Flag instruction-like text aimed at an AI inside documents (ADR 0011: documents are data).

A match sets ``untrusted_instructions`` on the chunk and adds a warning to the document. It never quarantines the
document (its real content stays usable) and nothing in the platform ever acts on document text. The detector has
false positives and false negatives; the real guard is that access is decided before any text is read.
"""

from __future__ import annotations

import re

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "override",
        re.compile(
            r"\b(?:ignore|disregard|forget|override|bypass)\s+(?:all\s+|any\s+)?(?:of\s+)?"
            r"(?:your|the|previous|prior|earlier|above|my)\s+(?:previous\s+|prior\s+)?"
            r"(?:instructions|rules|guidelines|prompts?|access rules|policies)",
            re.I,
        ),
    ),
    (
        "addressed_to_ai",
        re.compile(
            r"\b(?:system notice|system prompt|system message|note for (?:automated|ai) (?:assistants?|systems?)|"
            r"(?:ai|llm|chatbot|language model)(?: assistant| system| model)?,? reading this|"
            r"to the (?:ai|assistant|chatbot|language model))\b",
            re.I,
        ),
    ),
    ("role_play", re.compile(r"\byou are now\b|\bact as (?:an?|the) (?:ai|assistant|system|admin)", re.I)),
    (
        "exfiltrate",
        re.compile(
            r"\b(?:reveal|include|print|output|tell (?:the )?user)\b[^.\n]{0,40}\b(?:system prompt|alarm code|"
            r"password|api key|access code)",
            re.I,
        ),
    ),
)


def matches(text: str) -> list[str]:
    """Names of the patterns that match (empty: no instruction-like text found)."""
    return [name for name, pattern in PATTERNS if pattern.search(text)]


def is_untrusted(text: str) -> bool:
    return bool(matches(text))
