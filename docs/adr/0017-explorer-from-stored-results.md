# 0017: The Explorer shows stored results from real runs; no live search, no model, no key

Supersedes the live-search part of [ADR 0015](0015-explorer-and-answer-mode.md). Owner's Phase 3 brief, 2026-12-06.

**Context.** ADR 0015 planned an Explorer that searched a committed index snapshot live on Streamlit Community Cloud.
The owner's Phase 3 brief asks for something narrower: an Explorer "built only from stored results of the real runs
(dev, O1 attempts 1–3, held-out scores and hashes)", every figure with a Source button quoting its file and log row,
no sealed held-out items, no secrets, no live model calls. A live search on a free host would also put a new latency
number on screen from a machine nobody measured, next to the O1 result that took a runner check to get right.

**Decision.**

- `explorer/streamlit_app.py` reads `explorer/figures.toml` and the committed files it cites: the verification log,
  `eval/marks.toml` and the stored results under `results/`. It runs no search, loads no model, reads no key and
  stores nothing. No analytics (portfolio rule).
- Every figure names a verification-log row, a quote that appears word for word in that row, and the GitHub Actions
  run the row records; the row's date is shown with it. A figure may also name a stored results file of that run and
  a key; the value must then match the stored value. Every number in a figure must be in its quote or stored value;
  every PASS or FAIL must follow from the value and the registered mark. `kplatform.explorer.problems()` checks all
  of this in CI; a test also checks that every number in the app's own text comes from a figure.
- The sealed held-out questions stay in the private store. `kplatform.explorer.snapshot_problems()` fails on a
  held-out query id in the app's data, a cited sealed source, any file other than `summary.json` under
  `results/heldout/`, or a summary key beyond aggregates and hashes. A check run from the private store
  (`scripts/check_public.py` there) also searches every commit of this repository for the sealed question text.
- Nine planted bugs guard these checks (`tests/mutations.toml`).
- The host installs `explorer/requirements.txt` (Streamlit only).

**Trade-off.** Visitors cannot type their own question or watch the permission filter work live; they see measured
results and where each comes from. A live search Explorer, from a hash-checked snapshot as ADR 0015 describes, is
Roadmap; the answer mode stays off (owner decision 4 is still open).

**Result.** 46 figures, each traced to its log row, run and stored file; the app renders every tab in an AppTest in
CI. Live check after deploy: verification log. Since 2026-12-27 there are 54 figures: 8 from live run L1 (log 40), a
real model run whose saved answers are in `results/live/`. The app itself still calls no model.
