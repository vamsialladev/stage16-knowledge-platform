"""Stage 16 Knowledge Platform Explorer: stored results from real runs, each figure with a Source button.

No model is called, no key is read, no search runs and nothing is stored. Every figure comes from
`explorer/figures.toml`, which `kplatform.explorer.problems()` checks against the verification-log row and the stored
results file it quotes. The sealed held-out questions are not here: only their hash and aggregate scores. Run it:

    .venv\\Scripts\\python -m streamlit run explorer/streamlit_app.py

Simulated client engagement for a fictional hotel group; synthetic personal data; real public documents.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from kplatform import explorer as rx  # noqa: E402

REPO = "https://github.com/vamsialladev/stage16-knowledge-platform"
COLOURS = {
    "PASS": "green",
    "FAIL": "red",
    "CHECK PASS": "green",
    "VALID RUNNER": "blue",
    "INVALID-RUNNER": "orange",
    "REPORTED": "gray",
    "INFO": "gray",
}
# The headline figures, with a short label that fits a metric; the full label is in the help and the Source.
OVERVIEW = {
    "h-q1": "Held-out recall@5",
    "h-safety": "Leaks and stale results",
    "h-b0-leak": "Naive index: leaks",
    "o1-verdict": "Search p95 (O1)",
}
GROUP_NAMES = {
    "dev": "Dev set",
    "o1": "O1 latency",
    "heldout": "Held-out",
    "answers": "Real model answers",
    "ops": "Operations and privacy",
}


def badge(verdict: str) -> str:
    return f":{COLOURS[verdict]}-badge[{verdict}]"


def source_button(figure: rx.Figure, key: str) -> None:
    """The Source button: the log row and its date, the run, the stored file, and the exact source text."""
    with st.popover("Source", key=f"src-{key}"):
        st.markdown(f"**{figure.label}**: {figure.value}  \nFrom {rx.where(figure)}")
        st.caption("Quoted word for word from the verification-log row:")
        st.code(figure.quote, language=None, wrap_lines=True)
        st.caption("The whole row:")
        st.code(rx.log_row(figure.row), language=None, wrap_lines=True)
        if figure.file:
            st.markdown(f"[Open the stored file on GitHub]({REPO}/blob/main/{figure.file})")


def figure_rows(figures: list[rx.Figure], prefix: str) -> None:
    for figure in figures:
        name, value, mark, verdict, source = st.columns([5, 3, 1.6, 2, 1.4], vertical_alignment="center")
        name.markdown(figure.label + (f"  \n:gray[{figure.note}]" if figure.note else ""))
        value.markdown(f"**{figure.value}**")
        mark.markdown(f"mark {figure.mark}" if figure.mark else ":gray[no mark]")
        verdict.markdown(badge(figure.verdict))
        with source:
            source_button(figure, f"{prefix}-{figure.id}")


def group_tab(figures: list[rx.Figure], group: str) -> None:
    for section, members in rx.sections(figures, group).items():
        st.subheader(section)
        figure_rows(members, group)


def overview_tab(figures: list[rx.Figure]) -> None:
    lookup = rx.by_id(figures)
    columns = st.columns(len(OVERVIEW))
    for column, (figure_id, short) in zip(columns, OVERVIEW.items(), strict=True):
        figure = lookup[figure_id]
        with column:
            # A metric cuts long values off, so it shows the headline and the rest goes in a caption.
            head, _, rest = figure.value.partition(" (")
            st.metric(short, head, help=figure.label + (f". Mark {figure.mark}." if figure.mark else "."))
            st.caption(f"({rest}" if rest else " ")
            st.markdown(badge(figure.verdict))
            source_button(figure, f"overview-{figure.id}")
    verdict, cost, deep = lookup["o1-verdict"], lookup["o1-cost"], lookup["sweep-20"]
    slow = lookup["h-latency"]
    st.markdown(
        "**What this shows.** One search platform for every AI app at the hotel group: it checks each document, "
        "keeps only the current version, removes personal data before indexing, and returns only what the caller may "
        "read. On a sealed set of questions written before any search code and scored once, it found more than the "
        "naive index each app builds today and returned nothing the caller may not read."
    )
    st.markdown(
        f"**Speed, both sides.** O1 passes at rerank depth 15: worst p95 {verdict.value} on a valid runner. That "
        f"costs one retrieval miss: {cost.value}. Depth 20 measured {deep.value.split(',')[0]}. The held-out job's "
        f"p95 ({slow.value}) came from a slow private runner and is information only, not a verdict."
    )


def evidence_tab(figures: list[rx.Figure]) -> None:
    st.markdown(
        "Every figure in this app, with the verification-log row, the run and the stored file it comes from. Search or "
        "filter, then open a figure's Source button on its own tab."
    )
    left, right = st.columns([3, 2])
    with left:
        text = st.text_input("Search figures, files or runs", key="search")
    with right:
        groups = st.multiselect("Part", list(GROUP_NAMES), format_func=GROUP_NAMES.get, key="groups")
    shown = rx.search(figures, text, groups)
    st.caption(f"Showing {len(shown)} of {len(figures)} figures.")
    st.dataframe(
        [
            {
                "ID": f.id,
                "Part": GROUP_NAMES[f.group],
                "Figure": f.label,
                "Value": f.value,
                "Verdict": f.verdict,
                "Log row": f.row,
                "Date": rx.row_date(f.row),
                "Run": f.run,
                "Stored file": f.file,
            }
            for f in shown
        ],
        hide_index=True,
        width="stretch",
    )


def main() -> None:
    st.set_page_config(page_title="Stage 16 Knowledge Platform Explorer", page_icon="📚", layout="wide")
    st.title("Knowledge Platform Explorer")
    st.markdown(
        "Stage 16: one search platform for a hotel group's AI apps. **Simulated client engagement** for a fictional "
        "hotel group; **synthetic personal data**; real public documents. **Stored results from real runs:** GitHub "
        "Actions runs with the real open models, the real documents and Postgres, and one run of a real AI model. "
        "Nothing runs here: no search, no model, no key. Every figure has a **Source** button with its "
        "verification-log row, run and file."
    )
    figures = rx.load()
    runs = ", ".join(f"{run} ({date})" for run, date in rx.runs(figures))
    st.caption(f"Runs shown: {runs}. Code and every record: [{REPO.removeprefix('https://')}]({REPO}).")
    tabs = st.tabs(["Overview", *GROUP_NAMES.values(), "Evidence"])
    with tabs[0]:
        overview_tab(figures)
    with tabs[1]:
        st.caption(
            "Questions I wrote while building it, so these flatter the system. The marks were registered before any "
            "search code."
        )
        group_tab(figures, "dev")
    with tabs[2]:
        st.caption(
            "Every attempt is kept, valid or not. A runner slower than the limit is refused before any query is "
            "timed; the first valid run is the verdict, and a rule written beforehand picks the depth."
        )
        group_tab(figures, "o1")
    with tabs[3]:
        st.caption(
            "Questions sealed in a private repository before any search code, scored once after the configuration "
            "was frozen. Only the set's hash and the aggregate scores are public. I wrote these too, so this is a "
            "check against tuning to the dev set, not independent evidence."
        )
        group_tab(figures, "heldout")
    with tabs[4]:
        st.caption(
            "Measured (real model run on synthetic data). Claude Haiku 5.5 answered the dev questions from the "
            "platform's passages, each question 3 times. Code checked every answer; no second model judged anything. "
            "These are the public dev questions, not a held-out set. The run is finished: nothing is asked here."
        )
        group_tab(figures, "answers")
    with tabs[5]:
        group_tab(figures, "ops")
    with tabs[6]:
        evidence_tab(figures)
    st.divider()
    st.caption(
        "Read-only: no model calls, no keys, no sign-in, no analytics. Simulated organisation; synthetic personal "
        "data. Vamsi Alla."
    )


main()
