"""Person names from a small open NER model: spaCy ``en_core_web_sm`` 3.8.0 (MIT), CPU only (ADR 0007).

The model is installed from its release wheel, pinned by SHA-256 in ``requirements-platform.txt``. It is used in
CI and in the platform's container, never on the laptop (plan section 8). Long documents are processed in blocks
cut at line breaks, because spaCy refuses texts over one million characters.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Iterator
from functools import lru_cache
from typing import Any

MODEL = "en_core_web_sm"
BLOCK_CHARS = 50_000
# Only the named-entity recogniser (and the shared token vectors it may listen to) is needed.
DISABLED = ("parser", "tagger", "attribute_ruler", "lemmatizer", "senter")


def available() -> bool:
    return importlib.util.find_spec("spacy") is not None and importlib.util.find_spec(MODEL) is not None


@lru_cache(maxsize=1)
def _nlp() -> Any:
    import spacy

    nlp = spacy.load(MODEL, exclude=list(DISABLED))
    nlp.max_length = max(nlp.max_length, BLOCK_CHARS * 2)
    return nlp


def blocks(text: str, size: int | None = None) -> Iterator[tuple[int, str]]:
    """(offset, block) pieces of at most ``size`` characters, cut after a line break where possible."""
    size = size or BLOCK_CHARS
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind("\n", start, end)
            end = cut + 1 if cut > start else end
        yield start, text[start:end]
        start = end


def find_names(text: str) -> list[tuple[int, int]]:
    """Character spans of PERSON entities."""
    pieces = list(blocks(text))
    spans: list[tuple[int, int]] = []
    for (offset, _), doc in zip(pieces, _nlp().pipe(piece for _, piece in pieces), strict=True):
        spans.extend((offset + ent.start_char, offset + ent.end_char) for ent in doc.ents if ent.label_ == "PERSON")
    return spans
