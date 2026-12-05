from __future__ import annotations

import json
from pathlib import Path

import pytest

from kplatform import ner
from kplatform.store import PgStore
from scripts import ingest_corpus, load_corpus, pii_eval


def test_refuses_without_a_local_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KP_DATABASE_URL", raising=False)
    assert load_corpus.main([]) == 2
    monkeypatch.setenv("KP_DATABASE_URL", "postgresql://u:p@db.example.com:5432/kp")
    assert load_corpus.main([]) == 2


@pytest.mark.skipif(ner.available(), reason="checks the message shown when the model is missing")
def test_ner_flag_needs_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KP_DATABASE_URL", "postgresql://u:p@localhost:5432/kp")
    assert load_corpus.main(["--ner"]) == 2
    assert pii_eval.main(["--ner"]) == 2
    assert ingest_corpus.main(["--ner", "--skip-public"]) == 2


def test_pii_eval_writes_its_report(tmp_path: Path) -> None:
    assert pii_eval.main(["--count", "16", "--out", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "pii-eval-rules.json").read_text(encoding="utf-8"))
    assert report["records"] == 16 and report["total"] > 16
    assert report["seed"] == 16 and all(set(miss) == {"record", "type"} for miss in report["missed"])


def test_only_a_tuning_seed_shows_what_was_missed(tmp_path: Path) -> None:
    """Seed 16 is the scored set (handoff A31): its misses are listed by number only."""
    assert pii_eval.main(["--count", "16", "--seed", "17", "--out", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "pii-eval-rules-seed17.json").read_text(encoding="utf-8"))
    assert report["seed"] == 17 and report["missed"]
    assert all(miss["value"] in miss["text"] for miss in report["missed"])


def test_the_whole_catalogue_loads_into_postgres_and_matches_the_oracle(
    pg_dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KP_DATABASE_URL", pg_dsn)
    assert load_corpus.main(["--today", "2026-12-04"]) == 0
    store = PgStore(pg_dsn)
    try:
        assert store.count("documents") == 28 and store.count("quarantine") == 1
        assert load_corpus.check(store) == []
        with store.transaction() as cur:  # plant a second current version
            cur.execute("UPDATE documents SET is_current = true WHERE doc_id = 'a-br-policies-2024'")
        assert any("current versions" in problem for problem in load_corpus.check(store))
    finally:
        store.reset()
        store.close()
