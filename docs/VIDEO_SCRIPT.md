# Video script: Stage 16, AI Data and Knowledge Platform (1:29)

> Simulated engagement for a fictional hotel group. Synthetic personal data and hotel policies; real public-domain
> regulatory documents. Recorded from the Knowledge Platform Explorer (a local run of the commit on `main`, the
> same code as the deployed app): it shows stored results from real runs and calls no model. The narration is an
> AI voice, so the title card and a corner label say "AI-narrated"; my own voice replaces it when I record one
> (guide: `RECORDING_GUIDE.md` in the portfolio tooling). This replaces the interim script recorded over the
> repository's pages.

**Voice:** first person, plain, like explaining it to a colleague. No hype words.

**Where the numbers come from** (every one is on screen in the same shot, with a Source button naming its row):

| Numbers | Verification log | Run |
|---|---|---|
| Held-out recall@5 0.879 against 0.697; naive leaks 16 of 40; S1 to S5 0 | 34 | 47583405451 |
| Held-out job p95 2,705.4 / 2,752.8 / 2,687.0 ms on a 2-CPU private runner (information only) | 34 | 47583405451 |
| Dev recall@5 0.904 against 0.673 | 33 | 47576554202 |
| Runner check: two runners INVALID-RUNNER (194.7 and 198.9 ms), the third VALID (104.8 ms; limit 135.8 ms) | 31, 32 | 47472542689, 47520292589 |
| Depth 15 worst p95 714.5 ms against 800 ms; costs one property question (d29) that depth 20 finds | 32 | 47520292589 |
| Forget: 0 canary hits in 3 runs | 24 | 47432758692 |
| Planted bugs 75 of 75 | 37 | 47662141103 |

Spoken roundings: 0.879 is "eighty-eight percent", 0.697 "seventy", 0.904 "ninety", 0.673 "sixty-seven", the
held-out job's p95 "about two point seven seconds".

## Shot list

| Step | On screen | Narration |
|---|---|---|
| Title | "Knowledge Platform Explorer", "Stage 16 · stored results from real runs", "AI-narrated" | (none) |
| intro | Overview: the four headline figures | "Every AI app at this hotel group searched its own copy of the documents. So I built one search platform for all of them. The hotel group is simulated; these are stored results from real runs." |
| heldout | Held-out tab: the platform rows, then the naive baseline rows | "The real test: forty sealed questions, written before any search code and scored once. Recall at five was eighty-eight percent; the naive index got seventy. The platform leaked nothing; the naive index leaked on sixteen." |
| source | The held-out recall's Source popover: log row 34, the run, the stored file | "Every figure has a Source button that quotes its log row word for word." |
| dev | Dev set tab: the platform's recall | "The dev set agreed: ninety percent," |
| devb0 | Dev set tab: the naive baseline rows | "against sixty-seven for the naive index." |
| runners | O1 latency tab: the runner check, two INVALID-RUNNER and one VALID RUNNER | "Speed was harder. The latency job checks the runner first, and two slow runners were refused before a fair one came up." |
| depth | The O1 verdict and what it costs (depth 15 against depth 20) | "There, rerank depth fifteen passed: seven hundred and fourteen point five milliseconds, against eight hundred. It costs one property question that depth twenty finds." |
| slow | Held-out tab: the timing row marked INFO | "The held-out job's p95, about two point seven seconds, came from a slow runner: not a verdict." |
| ops | Operations and privacy tab: forget, then planted bugs | "Deleting a document left zero traces in three runs, and seventy-five planted bugs each made a test fail." |
| close | Evidence tab: every figure with its source | "Every figure, its source, and the code are linked below." |

## How it is made

Storyboard `stage16_knowledge_explorer.py` in the portfolio video tooling (video-kit at `2691182` or later: the
true-peak limiter). It drives the Explorer at 1280×720, narrates with a local Kokoro voice, burns in captions from
the exact sentence timings, and fails the render unless the audio is -16 LUFS ±1 with a true peak at or below
-1.0 dBTP.

## Tested inputs

The app is read-only and takes no input; each step only switches a tab, scrolls, or opens a Source popover. Every
number in the narration was checked against the figure on screen in the same step before this script was
committed.

## AI narration (used in docs/video/demo-ai-voice.mp4)

Until I record my own voice, the demo video (1:29) is narrated by an AI voice (Kokoro `af_heart`, local) and labelled "AI-narrated" on screen and here. It was recorded from a local run of the Knowledge Platform Explorer (the commit on main) with Playwright; the captions are the narration, timed to the voice. `/` marks a pause.

| Step | Narration |
|---|---|
| intro | Every AI app at this hotel group searched its own copy of the documents. / So I built one search platform for all of them. / The hotel group is simulated; these are stored results from real runs. |
| heldout | The real test: forty sealed questions, written before any search code and scored once. / Recall at five was eighty-eight percent; the naive index got seventy. / The platform leaked nothing; / the naive index leaked on sixteen. |
| source | Every figure has a Source button that quotes its log row word for word. |
| dev | The dev set agreed: ninety percent, |
| devb0 | against sixty-seven for the naive index. |
| runners | Speed was harder. / The latency job checks the runner first, / and two slow runners were refused before a fair one came up. |
| depth | There, rerank depth fifteen passed: seven hundred and fourteen point five milliseconds, against eight hundred. / It costs one property question that depth twenty finds. |
| slow | The held-out job's p95, about two point seven seconds, / came from a slow runner: not a verdict. |
| ops | Deleting a document left zero traces in three runs, / and seventy-five planted bugs each made a test fail. |
| close | Every figure, its source, and the code are linked below. |
