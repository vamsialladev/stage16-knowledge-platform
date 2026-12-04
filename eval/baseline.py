"""B0, the naive baseline of registration 001 (eval/preregistration.md section 1).

What an app team builds alone: every catalogue document in one index (every tenant, every version, no quality
gate), fixed 800-character windows with 100 characters of overlap, the same embedding model, cosine top 5 over
everything. No access rules, no versions, no redaction. Text comes from the platform's own parsers, so the
comparison is about the platform's features, not about PDF parsing.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from kplatform import catalog, chunking, connectors, parsers

SIZE = 800
OVERLAP = 100


@dataclass(frozen=True)
class BaselineChunk:
    doc_id: str
    ordinal: int
    text: str


def build_chunks(catalog_path: Path = catalog.CATALOG, data_root: Path = catalog.ROOT / "data") -> list[BaselineChunk]:
    """Parse every catalogue document that has a file and cut it into fixed windows. A document with no text
    (the scanned PDF) contributes nothing; any other parse error stops the run rather than shrink the baseline."""
    out: list[BaselineChunk] = []
    for item in connectors.FolderConnector(catalog_path, data_root).scan():
        if not item.path.is_file():
            continue
        parsed = parsers.parse_bytes(item.path.read_bytes(), item.path.suffix)
        doc_id = str(item.entry["id"])
        for piece in chunking.fixed_chunks(parsed.text, SIZE, OVERLAP):
            out.append(BaselineChunk(doc_id, piece.ordinal, piece.text))
    return out


class Baseline:
    """Exact cosine search over every chunk; ties broken by position, so results are deterministic."""

    def __init__(self, chunks: Sequence[BaselineChunk], embedder: Any) -> None:
        self.chunks = list(chunks)
        self.embedder = embedder
        vectors = np.asarray(embedder.embed_passages([c.text for c in self.chunks]), dtype=np.float64)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        self.vectors = vectors / np.where(norms == 0, 1.0, norms)

    def search(self, query: str, k: int = 5) -> list[BaselineChunk]:
        q = np.asarray(self.embedder.embed_query(query), dtype=np.float64)
        q = q / (np.linalg.norm(q) or 1.0)
        scores = self.vectors @ q
        order = np.lexsort((np.arange(len(scores)), -scores))[:k]
        return [self.chunks[i] for i in order]
