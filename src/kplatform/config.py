"""The platform configuration in ``config/platform.toml`` (tuned on dev only, frozen before held-out)."""

from __future__ import annotations

import hashlib
import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[2] / "config" / "platform.toml"


@dataclass(frozen=True)
class SearchConfig:
    k: int = 5
    bm25_depth: int = 50
    vector_depth: int = 50
    rrf_k: int = 60
    rerank_depth: int = 30
    bm25_k1: float = 1.2
    bm25_b: float = 0.75

    def __post_init__(self) -> None:
        for name in ("k", "bm25_depth", "vector_depth", "rrf_k", "rerank_depth"):
            if getattr(self, name) < 1:
                raise ValueError(f"search.{name} must be at least 1")
        if self.rerank_depth < self.k:
            raise ValueError("search.rerank_depth must be at least k")
        if not 0.0 <= self.bm25_b <= 1.0 or self.bm25_k1 < 0:
            raise ValueError("BM25 needs 0 <= b <= 1 and k1 >= 0")


@dataclass(frozen=True)
class PlatformConfig:
    strategy: str
    cap: int
    search: SearchConfig
    embedding: str
    embedding_dim: int
    reranker: str
    query_instruction: str
    watch_interval: int


def load(path: Path = CONFIG) -> PlatformConfig:
    with path.open("rb") as handle:
        raw = tomllib.load(handle)
    chunking, models = raw["chunking"], raw["models"]
    if chunking["strategy"] not in {"structure", "fixed"}:
        raise ValueError(f"unknown chunking strategy {chunking['strategy']!r}")
    return PlatformConfig(
        strategy=chunking["strategy"],
        cap=int(chunking["cap"]),
        search=SearchConfig(**raw["search"]),
        embedding=models["embedding"],
        embedding_dim=int(models["embedding_dim"]),
        reranker=models["reranker"],
        query_instruction=models.get("query_instruction", ""),
        watch_interval=int(raw["watch"]["interval_seconds"]),
    )


def digest(path: Path = CONFIG) -> str:
    """SHA-256 of the file with line endings normalised to LF (the value written to the verification log)."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
