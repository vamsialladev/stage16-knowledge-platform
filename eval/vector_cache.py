"""A disk cache of passage vectors for evaluation runs (SQLite, standard library).

Embedding every chunk on a CI runner's CPU takes about 17 minutes (verification log 23), and the baseline, the
platform and the fixed-chunk ablation embed mostly the same text. The cache stores what the real model returned,
keyed by SHA-256 of (model name, passage text); a cached vector is the model's own output from an earlier run,
never a stand-in. Query vectors are never cached here, so query latency is always measured in full.
"""

from __future__ import annotations

import hashlib
import sqlite3
from array import array
from collections.abc import Sequence
from pathlib import Path
from typing import Any


def key(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}\x00passage\x00{text}".encode()).hexdigest()


class CachedEmbedder:
    """Wraps an embedder; ``embed_passages`` reads and fills the cache, everything else is passed through."""

    def __init__(self, inner: Any, path: Path, model: str) -> None:
        self.inner = inner
        self.model = model
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, data BLOB NOT NULL)")
        self.hits = 0
        self.misses = 0

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        keys = [key(self.model, t) for t in texts]
        found: dict[str, list[float]] = {}
        for start in range(0, len(keys), 500):
            part = keys[start : start + 500]
            marks = ",".join("?" * len(part))  # placeholders only; the keys are bound parameters
            query = f"SELECT key, data FROM vectors WHERE key IN ({marks})"  # noqa: S608
            for k, blob in self.db.execute(query, part):
                found[k] = list(array("f", blob))
        todo = [i for i, k in enumerate(keys) if k not in found]
        self.hits += len(texts) - len(todo)
        self.misses += len(todo)
        if todo:
            fresh = self.inner.embed_passages([texts[i] for i in todo])
            rows = []
            for i, vector in zip(todo, fresh, strict=True):
                packed = array("f", vector)
                found[keys[i]] = list(packed)  # the same float32 values a cache hit returns
                rows.append((keys[i], packed.tobytes()))
            self.db.executemany("INSERT OR REPLACE INTO vectors (key, data) VALUES (?, ?)", rows)
            self.db.commit()
        return [found[k] for k in keys]

    def close(self) -> None:
        self.db.close()

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)
