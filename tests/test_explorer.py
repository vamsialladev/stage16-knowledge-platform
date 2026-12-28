"""The Explorer's figures trace to their sources, and no sealed held-out item reaches the app's data.

The committed figures are checked against the real verification log and stored results. Each guard is also tested on
a tiny throwaway repository (a one-row log, the registered marks, one stored file), so a planted bug in the checker
makes one of these tests fail (tests/mutations.toml). No network, no model, no key.
"""

from __future__ import annotations

import ast
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from kplatform import explorer as rx

REAL_ROOT = rx.ROOT
APP = REAL_ROOT / "explorer" / "streamlit_app.py"
RUN = "47000000001"
ROW = (
    f"| 1 | 2026-12-01 | Actions run {RUN}; report in `results/dev/dev-{RUN}/` | a dev run | "
    "Q1 recall@5 0.904 (CI 0.808 to 0.981) ≥ 0.75; **S1 to S5 all 0**; H1 +0.050 (CI −0.020 to +0.120) |"
)


@pytest.fixture
def tiny(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway repository: one log row, the registered marks, one stored report, an explorer folder."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "verification-log.md").write_text(f"# Log\n\n{ROW}\n", encoding="utf-8")
    (tmp_path / "eval").mkdir()
    shutil.copy(REAL_ROOT / "eval" / "marks.toml", tmp_path / "eval" / "marks.toml")
    report = tmp_path / "results" / "dev" / f"dev-{RUN}" / "report.json"
    report.parent.mkdir(parents=True)
    report.write_text(json.dumps({"systems": {"P": {"recall_at_5": {"estimate": 0.9038}}}}), encoding="utf-8")
    (tmp_path / "explorer").mkdir()
    (tmp_path / "explorer" / "figures.toml").write_text('version = 1\n[[figure]]\nid = "a"\n', encoding="utf-8")
    (tmp_path / "explorer" / "streamlit_app.py").write_text("print('app')\n", encoding="utf-8")
    monkeypatch.setattr(rx, "ROOT", tmp_path)
    rx._read.cache_clear()
    yield tmp_path
    rx._read.cache_clear()


def good() -> rx.Figure:
    return rx.Figure(
        id="q1",
        group="dev",
        section="Dev",
        label="Recall@5 (Q1)",
        value="0.904 (CI 0.808 to 0.981)",
        verdict="PASS",
        mark="≥ 0.75",
        mark_field="quality.platform_recall_at_5_min",
        row=1,
        run=RUN,
        quote="Q1 recall@5 0.904 (CI 0.808 to 0.981) ≥ 0.75",
        file=f"results/dev/dev-{RUN}/report.json",
        field="systems.P.recall_at_5.estimate",
    )


# ---------------------------------------------------------------- the committed figures


def test_every_committed_figure_traces_to_its_source() -> None:
    figures = rx.load()
    assert len(figures) >= 40
    assert rx.problems(figures) == []


def test_the_committed_app_data_holds_no_sealed_item() -> None:
    assert rx.snapshot_problems() == []


def test_every_figure_names_a_dated_log_row_and_its_run() -> None:
    for figure in rx.load():
        assert figure.row is not None and figure.quote and figure.run, figure.id
        assert rx.row_date(figure.row), figure.id
        assert figure.run in rx.log_row(figure.row), figure.id


def test_the_o1_figures_state_both_sides() -> None:
    lookup = rx.by_id(rx.load())
    assert lookup["o1-verdict"].value == "714.5 ms" and lookup["o1-verdict"].verdict == "PASS"
    assert "d29" in lookup["o1-cost"].value and "0.923 → 0.904" in lookup["o1-cost"].value
    assert lookup["sweep-20"].value.startswith("970.3 ms")
    assert lookup["h-latency"].verdict == "INFO"
    assert [lookup[f"o1-attempt-{n}"].verdict for n in (1, 2, 3)] == ["INVALID-RUNNER"] * 2 + ["VALID RUNNER"]


def test_the_live_run_figures_show_the_missed_mark_and_name_the_kind_of_run() -> None:
    lookup = rx.by_id(rx.load())
    stale = lookup["l1-stale"]
    assert stale.verdict == "FAIL" and "0 of 24 are wrong" in stale.note and "registered score stays" in stale.note
    assert "live model run l1-2026-12-27" in rx.where(stale)
    assert "GitHub Actions run 47576554202" in rx.where(lookup["dev-q1"])


def test_the_live_run_figures_match_the_saved_answers() -> None:
    """The counts are counted again from the saved cases, so a figure can't drift from what the model wrote."""
    saved = json.loads((REAL_ROOT / "results/live/l1-2026-12-27/results.json").read_text(encoding="utf-8"))
    cases = saved["results"]["cases"]
    there = [c for c in cases if c["answerable"] and c["in_passages"]]
    missed = [c for c in cases if c["answerable"] and not c["in_passages"]]
    lookup = rx.by_id(rx.load())
    assert lookup["l1-wrong-refusal"].value == f"{sum(c['refused'] for c in there)} of {len(there)}"
    assert lookup["l1-missed-search"].value == f"{sum(c['refused'] for c in missed)} of {len(missed)}"
    assert lookup["l1-cites"].value == f"{sum(c['cites_gold'] for c in there)} of {len(there)}"


def test_every_number_the_app_writes_comes_from_a_figure() -> None:
    """Numbers in the app's own text (not the figures') must be in some figure's quote or value."""
    allowed = {"16"}  # the stage number
    for figure in rx.load():
        allowed |= rx.tokens(figure.quote) | rx.tokens(figure.value)
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    strings = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    stray = set().union(*(rx.tokens(text) for text in strings)) - allowed
    assert stray == set()


def test_a_changed_file_is_read_again(tmp_path: Path) -> None:
    # Streamlit Cloud updates a running server in place: a log cached before a push must not outlive the push.
    log = tmp_path / "verification-log.md"
    log.write_text("| 1 | old |\n", encoding="utf-8")
    assert rx.current_text(log) == "| 1 | old |\n"
    log.write_text("| 1 | old |\n| 2 | new |\n", encoding="utf-8")
    assert "| 2 | new |" in rx.current_text(log)


def test_the_app_reads_no_key_and_opens_no_connection() -> None:
    text = APP.read_text(encoding="utf-8")
    for word in ("st.secrets", "os.environ", "getenv", "requests", "urllib", "httpx", "anthropic", "socket"):
        assert word not in text, word


# ---------------------------------------------------------------- each guard on the throwaway repository


def test_a_good_figure_passes(tiny: Path) -> None:
    assert rx.problems([good()]) == []


@pytest.mark.parametrize(
    "change",
    [
        {"row": None},
        {"quote": ""},
        {"run": ""},
        {"quote": "", "run": ""},
    ],
)
def test_a_figure_without_a_source_fails(tiny: Path, change: dict) -> None:
    found = rx.problems([replace(good(), **change)])
    assert any("has no source" in problem for problem in found), found


def test_a_quote_that_is_not_in_its_row_fails(tiny: Path) -> None:
    found = rx.problems([replace(good(), quote="Q1 recall@5 0.904 (CI 0.808 to 0.990) ≥ 0.75")])
    assert any("quote not found" in problem for problem in found), found


def test_a_run_that_its_row_does_not_record_fails(tiny: Path) -> None:
    found = rx.problems([replace(good(), run="47999999999")])
    assert any("is not the run log row" in problem for problem in found), found


def test_a_row_that_does_not_exist_fails(tiny: Path) -> None:
    found = rx.problems([replace(good(), row=2)])
    assert any("has no row 2" in problem for problem in found), found


def test_a_number_not_in_the_source_fails(tiny: Path) -> None:
    found = rx.problems([replace(good(), note="On 52 answerable questions.")])
    assert any("numbers not in its source: ['52']" in problem for problem in found), found


def test_a_stored_value_that_differs_fails(tiny: Path) -> None:
    found = rx.problems([replace(good(), field="systems.P.recall_at_5.estimate", value="0.981 (CI 0.808 to 0.981)")])
    assert any("does not match systems.P.recall_at_5.estimate" in problem for problem in found), found


def test_a_stored_file_the_row_does_not_name_fails(tiny: Path) -> None:
    other = tiny / "results" / "dev" / "dev-47000000002" / "report.json"
    other.parent.mkdir(parents=True)
    other.write_text((tiny / "results" / "dev" / f"dev-{RUN}" / "report.json").read_text(), encoding="utf-8")
    found = rx.problems([replace(good(), file="results/dev/dev-47000000002/report.json")])
    assert any("does not name" in problem for problem in found), found


def test_a_figure_may_not_cite_the_sealed_store(tiny: Path) -> None:
    sealed = tiny / "stage16-knowledge-platform-sealed" / "report.json"
    sealed.parent.mkdir()
    sealed.write_text("{}", encoding="utf-8")
    found = rx.problems([replace(good(), file="stage16-knowledge-platform-sealed/report.json", field="")])
    assert any("may not be cited" in problem for problem in found), found


def test_a_pass_the_mark_does_not_give_fails(tiny: Path) -> None:
    figure = replace(good(), verdict="FAIL")
    found = rx.problems([figure])
    assert any("says FAIL but the value and the mark give PASS" in problem for problem in found), found


def test_a_mark_that_is_not_the_registered_one_fails(tiny: Path) -> None:
    found = rx.problems([replace(good(), mark="≥ 0.70")])
    assert any("does not match quality.platform_recall_at_5_min" in problem for problem in found), found


def test_a_pass_needs_a_mark(tiny: Path) -> None:
    found = rx.problems([replace(good(), mark="", mark_field="")])
    assert any("needs a registered mark" in problem for problem in found), found


def test_h1_needs_its_interval_above_zero(tiny: Path) -> None:
    figure = replace(
        good(),
        label="Gain (H1)",
        value="+0.120 (CI −0.020 to +0.120)",
        mark="≥ +0.10",
        mark_field="quality.min_effect_recall_at_5",
        quote="H1 +0.050 (CI −0.020 to +0.120)",
        file="",
        field="",
    )
    assert rx.judged(figure) == "FAIL"
    assert rx.judged(replace(figure, value="+0.120 (CI +0.020 to +0.220)")) == "PASS"


def test_emphasis_marks_are_ignored_in_quotes(tiny: Path) -> None:
    figure = replace(good(), label="Safety (S1 to S5)", value="0", mark="0", mark_field="safety.cross_tenant_leak_max",
                     quote="S1 to S5 all 0", file="", field="")  # fmt: skip
    assert rx.problems([figure]) == []


def test_a_duplicate_id_fails(tiny: Path) -> None:
    assert any("duplicate id" in problem for problem in rx.problems([good(), good()]))


# ---------------------------------------------------------------- sealed data never in the app's data


def test_a_sealed_item_in_the_app_data_fails(tiny: Path) -> None:
    figures = tiny / "explorer" / "figures.toml"
    figures.write_text(figures.read_text(encoding="utf-8") + 'note = "h07 was missed"\n', encoding="utf-8")
    found = rx.snapshot_problems(tiny)
    assert any("held-out query id 'h07'" in problem for problem in found), found


def test_a_sealed_item_in_the_app_fails(tiny: Path) -> None:
    app = tiny / "explorer" / "streamlit_app.py"
    app.write_text("MISSED = ['H12']\n", encoding="utf-8")
    found = rx.snapshot_problems(tiny)
    assert any("held-out query id 'H12'" in problem for problem in found), found


def test_the_app_data_may_not_name_the_sealed_store(tiny: Path) -> None:
    app = tiny / "explorer" / "streamlit_app.py"
    app.write_text("SOURCE = 'stage16-knowledge-platform-sealed/heldout_queries.jsonl'\n", encoding="utf-8")
    found = rx.snapshot_problems(tiny)
    assert any("names a sealed source" in problem for problem in found), found


def _summary(tiny: Path, data: dict) -> Path:
    path = tiny / "results" / "heldout" / "heldout-1" / "summary.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_an_aggregate_summary_passes(tiny: Path) -> None:
    real = REAL_ROOT / "results" / "heldout" / "heldout-47583405451" / "summary.json"
    _summary(tiny, json.loads(real.read_text(encoding="utf-8")))
    assert rx.snapshot_problems(tiny) == []


def test_per_query_held_out_data_fails(tiny: Path) -> None:
    _summary(tiny, {"queries": 40, "per_query": [{"query": "Is the pool heated?", "gold": "x"}]})
    found = rx.snapshot_problems(tiny)
    assert any("keys beyond aggregates and hashes" in problem for problem in found), found


def test_a_held_out_id_in_a_summary_fails(tiny: Path) -> None:
    _summary(tiny, {"queries": 40, "marks": [{"mark": "missed h03", "value": 0}]})
    found = rx.snapshot_problems(tiny)
    assert any("held-out query id 'h03'" in problem for problem in found), found


def test_any_other_file_under_held_out_results_fails(tiny: Path) -> None:
    path = _summary(tiny, {"queries": 40})
    (path.parent / "per_query.jsonl").write_text("{}\n", encoding="utf-8")
    found = rx.snapshot_problems(tiny)
    assert any("only summary.json" in problem for problem in found), found


# ---------------------------------------------------------------- the app itself


def test_the_app_renders_every_tab_with_a_source_for_every_figure() -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not app.exception
    assert [tab.label for tab in app.tabs] == [
        "Overview",
        "Dev set",
        "O1 latency",
        "Held-out",
        "Real model answers",
        "Operations and privacy",
        "Evidence",
    ]
    text = " ".join(block.value for block in app.markdown) + " ".join(c.value for c in app.caption)
    assert "Stored results from real runs" in text
    assert "Simulated client engagement" in text and "synthetic personal data" in text
    for run, date in rx.runs(rx.load()):
        assert f"{run} ({date})" in text
    assert "costs one retrieval miss" in text and "970.3 ms" in text and "not a verdict" in text
    figures = rx.load()
    popovers = [element for element in app.get("popover")]
    assert len(popovers) == len(figures) + 4  # every figure on its tab, plus the four overview figures


def test_the_app_shows_the_evidence_table_with_every_figure() -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(APP), default_timeout=60).run()
    table = app.dataframe[0].value
    assert len(table) == len(rx.load())
    assert set(table.columns) >= {"Log row", "Date", "Run", "Stored file"}
