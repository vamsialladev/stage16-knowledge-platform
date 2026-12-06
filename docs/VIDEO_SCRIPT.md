# Video script: Stage 16, AI Data and Knowledge Platform (about 85 seconds)

> Simulated engagement for a fictional hotel group. Synthetic personal data and hotel policies; real public-domain
> regulatory documents. Recorded from this public repository's pages on GitHub: every shot is a file you can open,
> and every number on screen is in that file. The Explorer app does not exist yet (Phase 3); its own video replaces
> this one when it does. If the narration is an AI voice, the title card and a corner label say "AI-narrated";
> my own voice replaces it when I record one (guide: `RECORDING_GUIDE.md` in the portfolio tooling).

**Voice:** first person, plain, like explaining it to a colleague. No hype words.

**Where the numbers come from:**

- Dev marks: `results/dev/dev-47576554202/report.md` (frozen configuration).
- O1: `results/o1/o1-47520292589-1/o1.md`; the refused runners in `results/o1/o1-47472542689-1/` and `-2/`.
- Held-out: `results/heldout/` (aggregates only).
- Planted bugs: `tests/mutations.toml` (65).

## Shot list

| Time | On screen | Narration |
|---|---|---|
| 0:00–0:03 | Title card: "Stage 16: AI Data and Knowledge Platform" (and "AI-narrated" if it is) | (none) |
| 0:03–0:15 | README, the first screen | "Every AI app at this hotel group searched its own copy of the documents. None of them knew which version was current, which hotel a policy belongs to, or who's allowed to read it. So I built one platform for all of them. The hotel data's made up; the regulations are real." |
| 0:15–0:30 | Dev report, the marks table, B0 and P side by side | "First I measured the naive way, the way each app does it today. In its worst run it showed something the caller shouldn't see on twenty-eight of sixty-two questions. The platform: zero. Zero stale versions, zero planted personal data, and recall went from sixty-seven to ninety percent." |
| 0:30–0:47 | O1 report: the refused runners, then the valid one | "Speed was harder. My first latency runs failed, and part of the reason was the machines: the same benchmark took a hundred and five milliseconds on one CI runner and a hundred and ninety-nine on another. So the job now checks the runner first, and refuses a slow one. Two were refused before a fair one came up." |
| 0:47–1:00 | The sweep table, depth 15 and depth 20 rows | "On that runner the pre-declared rule picked rerank depth fifteen. It passes: seven hundred and fourteen milliseconds against eight hundred. It also costs one question that depth twenty finds. Depth twenty took nine hundred and seventy. I kept both sides in the record." |
| 1:00–1:13 | README, held-out section | "Then the real test: forty questions I wrote before any search code, locked in a private repo and scored once, after the settings were frozen. Recall eighty-eight percent against seventy for the naive index, and zero leaks, zero stale versions. Nothing was changed after that." |
| 1:13–1:25 | `tests/mutations.toml`, scrolling | "And every guard has a planted bug: sixty-five of them, and each one has to make a test fail. The code, the results and every decision are linked below." |

## Tested inputs

| Step | Page opened |
|---|---|
| README | `https://github.com/vamsialladev/stage16-knowledge-platform` |
| Dev report | `results/dev/dev-47576554202/report.md` |
| O1 | `results/o1/o1-47472542689-1/o1.md`, then `results/o1/o1-47520292589-1/o1.md` |
| Held-out | README, section "Held-out set" |
| Planted bugs | `tests/mutations.toml` |

Every number in the narration was checked against the page in the same shot before this script was committed.
