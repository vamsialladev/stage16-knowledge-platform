"""The two open models, on CPU through FastEmbed (ONNX Runtime, no PyTorch; ADR 0013).

* ``Embedder``: ``BAAI/bge-small-en-v1.5`` (384 dimensions), FastEmbed's quantised ONNX build. Passages are embedded
  as they are (section path, then text); a query gets BGE's published retrieval instruction in front
  (``query_instruction`` in ``config/platform.toml``). Vectors are normalised to unit length.
* ``Reranker``: ``Xenova/ms-marco-MiniLM-L-6-v2`` cross-encoder; a higher score is more relevant.

Models load on first use and are downloaded by FastEmbed to ``KP_MODEL_DIR`` (default ``models/``, git-ignored).
Downloads happen in CI and in the platform's container only (plan section 8); unit tests use the fakes in
``tests/fakes.py`` and never load a model.
"""

from __future__ import annotations

import hashlib
import os
from collections import OrderedDict
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from kplatform import ranking

ROOT = Path(__file__).resolve().parents[2]


def model_dir() -> Path:
    return Path(os.environ.get("KP_MODEL_DIR", str(ROOT / "models")))


class Embedder(Protocol):
    name: str
    dim: int

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...

    def clear(self) -> None: ...


class Reranker(Protocol):
    name: str

    def score(self, query: str, texts: Sequence[str]) -> list[float]: ...


class QueryCache:
    """A small least-recently-used cache of query vectors, keyed by a hash of the query (no text kept)."""

    def __init__(self, size: int = 512) -> None:
        self.size = size
        self.items: OrderedDict[str, list[float]] = OrderedDict()

    @staticmethod
    def key(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def get(self, text: str) -> list[float] | None:
        key = self.key(text)
        if key in self.items:
            self.items.move_to_end(key)
            return self.items[key]
        return None

    def put(self, text: str, vector: list[float]) -> None:
        self.items[self.key(text)] = vector
        self.items.move_to_end(self.key(text))
        while len(self.items) > self.size:
            self.items.popitem(last=False)

    def clear(self) -> None:
        self.items.clear()

    def __len__(self) -> int:
        return len(self.items)


class FastEmbedder:
    def __init__(self, name: str, dim: int, query_instruction: str = "", batch_size: int = 64) -> None:
        self.name = name
        self.dim = dim
        self.query_instruction = query_instruction
        self.batch_size = batch_size
        self.cache = QueryCache()
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(model_name=self.name, cache_dir=str(model_dir()))
        return self._model

    def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = [
            ranking.normalise([float(x) for x in v])
            for v in self._load().embed(list(texts), batch_size=self.batch_size)
        ]
        for vector in vectors:
            if len(vector) != self.dim:
                raise ValueError(f"{self.name} gave {len(vector)} dimensions, expected {self.dim}")
        return vectors

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed(texts) if texts else []

    def embed_query(self, text: str) -> list[float]:
        cached = self.cache.get(text)
        if cached is None:
            cached = self._embed([self.query_instruction + text])[0]
            self.cache.put(text, cached)
        return cached

    def clear(self) -> None:
        self.cache.clear()


class FastReranker:
    def __init__(self, name: str, batch_size: int = 32) -> None:
        self.name = name
        self.batch_size = batch_size
        self._model: Any = None

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        if self._model is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder

            self._model = TextCrossEncoder(model_name=self.name, cache_dir=str(model_dir()))
        return [float(s) for s in self._model.rerank(query, list(texts), batch_size=self.batch_size)]
