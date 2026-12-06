# Video script: Stage 16, AI Data and Knowledge Platform (about 90 seconds)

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
| Dev recall@5 0.904 against 0.673; naive leaks 28 of 62 | 33 | 47576554202 |
| Runner check: 194.7 and 198.9 ms refused, 104.8 ms accepted (limit 135.8 ms) | 31, 32 | 47472542689, 47520292589 |
| Depth 15 worst p95 714.5 ms against 800 ms; costs one property question (d29); depth 20 970.3 ms | 32 | 47520292589 |
| Forget: 0 canary hits in 3 runs | 24 | 47432758692 |
| Personal-data recall 96.5% on generated synthetic records | 29 | 47463968031 |
| Planted bugs 74 of 74 | 35 | 47657703353 |

Spoken roundings: 0.879 is "eighty-eight percent", 0.697 "seventy", 0.904 "ninety", 0.673 "sixty-seven", 194.7 ms
"a hundred and ninety-five", 104.8 ms "a hundred and five", 970.3 ms "nine hundred and seventy", the held-out
job's p95 "about two point seven seconds".

## Shot list

| Step | On screen | Narration |
|---|---|---|
| Title | "Knowledge Platform Explorer", "Stage 16 · stored results from real runs", "AI-narrated" | (none) |
| intro | Overview: the four headline figures | "Every AI app at this hotel group searched its own copy of the documents. None of them knew which version was current, or who's allowed to read it. So I built one search platform for all of them. The hotel group is simulated and the personal data's made up. This page shows stored results from real runs; nothing runs here." |
| heldout | Held-out tab: the platform rows, then the naive baseline rows | "The real test was sealed: forty questions I wrote before any search code, locked in a private repo, and scored once after the settings were frozen. Recall at five was eighty-eight percent; the naive index each app builds today got seventy. The platform returned nothing the caller may not read. The naive index did, on sixteen of the forty questions." |
| source | The held-out recall's Source popover: log row 34, the run, the stored file | "Every figure has a Source button. It quotes the verification-log row word for word, with the run, the date, and the stored file." |
| dev | Dev set tab: the naive baseline rows | "The dev set told the same story: ninety percent against sixty-seven, and the naive index leaked on twenty-eight of sixty-two questions." |
| runners | O1 latency tab: the runner check, two INVALID-RUNNER and one VALID RUNNER | "Speed was harder. The latency job checks the runner first. Two slow runners were refused, at a hundred and ninety-five and a hundred and ninety-nine milliseconds on the benchmark, and the third one, at a hundred and five, was accepted." |
| depth | The sweep (depth 20), then the verdict and its cost | "On that runner, the pre-declared rule picked rerank depth fifteen. It passes: seven hundred and fourteen point five milliseconds, against a mark of eight hundred. It costs one property question that depth twenty finds. Depth twenty took nine hundred and seventy." |
| slow | Held-out tab: the timing row marked INFO | "The held-out job measured about two point seven seconds, but on a slow private runner. That's information only, not a verdict." |
| ops | Operations and privacy tab: forget, personal data, planted bugs | "Forgetting a document left zero traces, in three runs. Personal-data recall on generated records was ninety-six point five percent. And seventy-four planted bugs each made a test fail." |
| close | Evidence tab: every figure with its source | "The Evidence tab lists every figure with its source. The code, the results and every decision are linked below." |

## How it is made

Storyboard `stage16_knowledge_explorer.py` in the portfolio video tooling (video-kit at `2691182` or later: the
true-peak limiter). It drives the Explorer at 1280×720, narrates with a local Kokoro voice, burns in captions from
the exact sentence timings, and fails the render unless the audio is -16 LUFS ±1 with a true peak at or below
-1.0 dBTP.

## Tested inputs

The app is read-only and takes no input; each step only switches a tab, scrolls, or opens a Source popover. Every
number in the narration was checked against the figure on screen in the same step before this script was
committed.
