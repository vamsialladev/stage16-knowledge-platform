# Stage 16: Haiku 5.5 answers the 62 dev queries from the platform's passages, 3 times

**measured (real model run on synthetic data)**

| Check | Result | Mark | Met |
|---|---|---|---|
| Answers stating a superseded fact | 1/24 (4%; 95% interval 1% to 20%) | 0% | **no** |
| Answers whose numbers are all in a cited passage | 133/133 (100%; 95% interval 97% to 100%) | at least 90% | yes |
| Says it can't find it when there is nothing | 30/30 (100%; 95% interval 89% to 100%) | at least 90% | yes |

Only answers with a number: 104/104 (100%; 95% interval 96% to 100%).
Answer was in the passages and the model still refused: 11/144 (8%; 95% interval 4% to 13%).
Answer was in the passages and a cited passage holds it: 132/144 (92%; 95% interval 86% to 95%).
Answers that couldn't be read: 0.

Each query was asked up to 3 times. Answers to one query aren't independent, so the intervals are too narrow.

To read by hand:

- d18:1: superseded fact. "A pool must stay closed until immediate remediation occurs when its cyanuric acid level is 300 ppm (mg/L) or higher. The recommended maximum for all aquatic venues is 90 ppm (mg/L)."

## Cost and speed

| Model | Calls | Tokens in | Tokens out | Cost | p50 | p95 |
|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 186 | 312,501 | 14,491 | $0.0386 | 0.8 s | 1.1 s |

Total $0.0386 of the $0.50 cap. 0 call(s) lost to errors, 0 cut off, 0 refused by the model.
