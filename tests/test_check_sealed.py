from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from scripts import check_sealed


def test_the_repository_passes() -> None:
    assert check_sealed.check() == []


def test_main_reports_ok(capsys: pytest.CaptureFixture[str]) -> None:
    assert check_sealed.main([]) == 0
    assert capsys.readouterr().out.startswith("OK:")


def test_main_reports_a_missing_sealed_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert check_sealed.main(["--verify", str(tmp_path)]) == 1
    assert "FAIL: missing file: heldout_queries.jsonl" in capsys.readouterr().out


def test_pins_match_the_registered_list() -> None:
    assert (check_sealed.ROOT / "eval" / "pins.sha256").read_text(encoding="utf-8") == check_sealed.pins_text()


@pytest.mark.parametrize(
    "path",
    ["sealed/heldout_queries.jsonl", "eval/heldout_queries.jsonl", "data/Held_Out_x.jsonl", "a/sealed/notes.md"],
)
def test_held_out_looking_files_are_refused(path: str) -> None:
    assert check_sealed.forbidden_paths([path]) == [path]


def test_ordinary_files_are_allowed() -> None:
    assert check_sealed.forbidden_paths(["eval/queries_dev.jsonl", "eval/sealed.sha256", "docs/plan.md"]) == []


def test_a_tracked_heldout_file_fails_the_check() -> None:
    problems = check_sealed.check(paths=["eval/queries_dev.jsonl", "eval/heldout_queries.jsonl"])
    assert problems == ["held-out file is tracked by git: eval/heldout_queries.jsonl"]


def test_verify_compares_real_files(tmp_path: Path) -> None:
    (tmp_path / "heldout_queries.jsonl").write_bytes(b"{}\n")
    digest = hashlib.sha256(b"{}\n").hexdigest()
    assert check_sealed.verify(tmp_path, {"heldout_queries.jsonl": digest}) == []
    wrong = {"heldout_queries.jsonl": "0" * 64}
    assert check_sealed.verify(tmp_path, wrong) == ["hash mismatch: heldout_queries.jsonl"]
    assert check_sealed.verify(tmp_path, {"other.jsonl": digest}) == ["missing file: other.jsonl"]


def test_crlf_and_lf_hash_the_same(tmp_path: Path) -> None:
    (tmp_path / "a").write_bytes(b"x\r\ny\r\n")
    (tmp_path / "b").write_bytes(b"x\ny\n")
    assert check_sealed.sha256_of(tmp_path / "a") == check_sealed.sha256_of(tmp_path / "b")


def test_hash_file_parsing() -> None:
    good = "# comment\n" + "a" * 64 + "  heldout_queries.jsonl\n"
    assert check_sealed.parse_hash_file(good) == {"heldout_queries.jsonl": "a" * 64}
    with pytest.raises(ValueError, match="bad hash line"):
        check_sealed.parse_hash_file("nothex  file\n")
    with pytest.raises(ValueError, match="listed twice"):
        check_sealed.parse_hash_file(("b" * 64 + "  f\n") * 2)


def test_a_changed_registered_file_is_caught(tmp_path: Path) -> None:
    root = tmp_path
    for name in check_sealed.REGISTERED:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"content of {name}\n", encoding="utf-8")
    (root / "eval" / "sealed.sha256").write_text("c" * 64 + "  heldout_queries.jsonl\n", encoding="utf-8")
    (root / "eval" / "pins.sha256").write_text(check_sealed.pins_text(root), encoding="utf-8")
    assert check_sealed.check(root=root, paths=[]) == []
    (root / "eval" / "marks.toml").write_text("loosened = true\n", encoding="utf-8")
    assert check_sealed.check(root=root, paths=[]) == [
        "pre-registered file changed or missing: hash mismatch: eval/marks.toml"
    ]


def test_every_registered_file_must_be_pinned(tmp_path: Path) -> None:
    (tmp_path / "eval").mkdir()
    (tmp_path / "eval" / "sealed.sha256").write_text("c" * 64 + "  heldout_queries.jsonl\n", encoding="utf-8")
    (tmp_path / "eval" / "pins.sha256").write_text("# empty\n", encoding="utf-8")
    problems = check_sealed.check(root=tmp_path, paths=[])
    assert any(p.startswith("eval/pins.sha256 does not pin") for p in problems)
