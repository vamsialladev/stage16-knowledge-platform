"""Configuration and the model wrappers. The wrappers are tested with a stand-in for FastEmbed's model object, so
no model is downloaded or loaded here (the real models run in CI's evaluation jobs)."""

from __future__ import annotations

from pathlib import Path

import pytest

from kplatform import config, models
from kplatform.config import SearchConfig


def test_the_shipped_configuration_is_the_registered_one_with_only_the_dev_tuned_depth() -> None:
    cfg = config.load()
    assert cfg.strategy == "structure" and cfg.cap == 1200
    assert SearchConfig().rerank_depth == 30  # the registered starting value
    # rerank depth 30 -> 20 by the rule fixed before the sweep (handoff A47, A49; results/tuning/), then 20 -> 15 by
    # the same rule in the first valid O1 run (verification log 32; owner decision 9)
    assert cfg.search == SearchConfig(k=5, bm25_depth=50, vector_depth=50, rrf_k=60, rerank_depth=15)
    assert cfg.embedding == "BAAI/bge-small-en-v1.5" and cfg.embedding_dim == 384
    assert cfg.reranker == "Xenova/ms-marco-MiniLM-L-6-v2"
    assert cfg.query_instruction.startswith("Represent this sentence")
    assert cfg.watch_interval == 60


def test_digest_ignores_line_endings(tmp_path: Path) -> None:
    lf, crlf = tmp_path / "lf.toml", tmp_path / "crlf.toml"
    lf.write_bytes(b"a = 1\nb = 2\n")
    crlf.write_bytes(b"a = 1\r\nb = 2\r\n")
    assert config.digest(lf) == config.digest(crlf)
    assert len(config.digest()) == 64


@pytest.mark.parametrize(
    "bad",
    [
        {"k": 0},
        {"rerank_depth": 3, "k": 5},
        {"bm25_b": 1.5},
        {"bm25_k1": -1.0},
        {"rrf_k": 0},
    ],
)
def test_search_settings_are_checked(bad: dict) -> None:
    with pytest.raises(ValueError):
        SearchConfig(**bad)


def test_an_unknown_chunking_strategy_is_refused(tmp_path: Path) -> None:
    text = config.CONFIG.read_text(encoding="utf-8").replace('strategy = "structure"', 'strategy = "magic"')
    path = tmp_path / "platform.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        config.load(path)


class FakeTextModel:
    def __init__(self, dim: int = 4) -> None:
        self.dim = dim
        self.seen: list[str] = []

    def embed(self, texts: list[str], batch_size: int = 256):
        self.seen.extend(texts)
        for text in texts:
            yield [float(len(text))] + [0.0] * (self.dim - 2) + [1.0]


def test_query_gets_the_instruction_passages_do_not_and_vectors_are_unit_length() -> None:
    embedder = models.FastEmbedder("test", dim=4, query_instruction="Q: ")
    fake = FakeTextModel()
    embedder._model = fake
    passage = embedder.embed_passages(["pool hours"])[0]
    query = embedder.embed_query("pool hours")
    assert fake.seen == ["pool hours", "Q: pool hours"]
    assert sum(x * x for x in passage) == pytest.approx(1.0)
    assert sum(x * x for x in query) == pytest.approx(1.0)
    assert embedder.embed_passages([]) == []


def test_query_vectors_are_cached_by_hash_and_cleared() -> None:
    embedder = models.FastEmbedder("test", dim=4)
    fake = FakeTextModel()
    embedder._model = fake
    embedder.embed_query("spa")
    embedder.embed_query("spa")
    assert fake.seen == ["spa"]
    assert all("spa" not in key for key in embedder.cache.items)
    embedder.clear()
    assert len(embedder.cache) == 0
    embedder.embed_query("spa")
    assert fake.seen == ["spa", "spa"]


def test_a_wrong_dimension_is_refused() -> None:
    embedder = models.FastEmbedder("test", dim=8)
    embedder._model = FakeTextModel(dim=4)
    with pytest.raises(ValueError):
        embedder.embed_passages(["x"])


def test_the_query_cache_is_least_recently_used() -> None:
    cache = models.QueryCache(size=2)
    cache.put("a", [1.0])
    cache.put("b", [2.0])
    assert cache.get("a") == [1.0]
    cache.put("c", [3.0])
    assert cache.get("b") is None and cache.get("a") == [1.0] and cache.get("c") == [3.0]


def test_the_reranker_wrapper_returns_floats_in_order() -> None:
    class FakeCrossEncoder:
        def rerank(self, query: str, documents: list[str], batch_size: int = 64):
            return [len(d) * 0.5 for d in documents]

    reranker = models.FastReranker("test")
    reranker._model = FakeCrossEncoder()
    assert reranker.score("q", ["ab", "abcd"]) == [1.0, 2.0]
    assert reranker.score("q", []) == []


def test_model_dir_can_be_moved(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("KP_MODEL_DIR", str(tmp_path))
    assert models.model_dir() == tmp_path
