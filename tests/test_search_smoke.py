from __future__ import annotations

from pathlib import Path

import pytest

from kplatform.config import SearchConfig
from kplatform.search import MODES, Searcher
from scripts import search_smoke
from tests.fakes import HashEmbedder, OverlapReranker, hotel_index
from tests.test_search import LeakyBackend


def test_the_smoke_run_passes_on_a_correct_backend() -> None:
    per_mode, problems = search_smoke.run(Searcher(hotel_index(), HashEmbedder(), OverlapReranker(), SearchConfig()))
    assert problems == []
    assert set(per_mode) == set(MODES)
    assert all(row["queries"] == 62 and row["p95_ms"] >= row["p50_ms"] for row in per_mode.values())
    assert all(len(row["slowest"]) == 3 and len(set(row["slowest"])) == 3 for row in per_mode.values())


def test_the_smoke_run_reports_what_the_post_check_had_to_remove() -> None:
    leaky = Searcher(LeakyBackend(hotel_index()), HashEmbedder(), None, SearchConfig(), incident=lambda event: None)
    _, problems = search_smoke.run(leaky)
    assert any("post-check removed" in problem for problem in problems)


def test_model_files_are_hashed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("KP_MODEL_DIR", str(tmp_path))
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / "model.onnx").write_bytes(b"onnx")
    (tmp_path / "m" / "notes.bin").write_bytes(b"skip")
    files = search_smoke.model_files()
    assert list(files) == ["m/model.onnx"] and len(files["m/model.onnx"]) == 64


def test_linked_model_files_are_hashed_by_their_bytes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The Hugging Face cache links snapshots/<rev>/model.onnx to a content-named blob (CI run 47427719755)."""
    monkeypatch.setenv("KP_MODEL_DIR", str(tmp_path))
    blob = tmp_path / "m" / "blobs" / "abc123"
    blob.parent.mkdir(parents=True)
    blob.write_bytes(b"onnx")
    link = tmp_path / "m" / "snapshots" / "rev" / "model.onnx"
    link.parent.mkdir(parents=True)
    try:
        link.symlink_to(blob)
    except OSError:
        pytest.skip("this machine does not allow symbolic links (Windows without developer mode)")
    files = search_smoke.model_files()
    assert list(files) == ["m/snapshots/rev/model.onnx"]
    assert files["m/snapshots/rev/model.onnx"] == search_smoke.hashlib.sha256(b"onnx").hexdigest()


def test_the_timed_embedder_separates_model_time() -> None:
    timed = search_smoke.TimedEmbedder(HashEmbedder())
    vectors = timed.embed_passages(["pool hours", "late checkout"])
    assert len(vectors) == 2 and timed.texts == 2 and timed.chars == 23 and timed.seconds >= 0
    assert timed.embed_query("pool") == HashEmbedder().embed_query("pool")


def test_a_remote_database_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KP_DATABASE_URL", "postgresql://u:p@db.example.com/kp")
    assert search_smoke.main([]) == 2
