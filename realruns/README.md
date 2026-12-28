# Live run L1: Claude Haiku 5.5 answers from the platform's passages

**Status: run once, on 2026-12-27.** 186 of 186 answers, none lost, $0.0386 of the $0.50 cap. Two of the three marks
were met; the first was not (1 of 24). Results: [results/live/l1-2026-12-27/](../results/live/l1-2026-12-27/report.md).
Everything below was written and sealed before the first model call and is unchanged. Simulated client engagement,
synthetic hotel documents.

**What went wrong in my check:** `superseded.toml` counts "90 ppm" as the old cyanuric acid rule for d18. The current
2024 code still has that limit; what is new is the 300 ppm closing level. So an answer that gave both, correctly, was
counted as stale. The sealed check and its score stay as they are.

Stage 16 measured search: which passages come back, and to whom. It never measured the answers a model writes from
them. The registration planned that as [live run L1](../eval/preregistration.md) (section 7), once there was a key and
an approval. The owner approved it on 2026-12-26.

## What runs

- 62 dev queries, 3 times each: 186 answers from Claude Haiku 5.5 (`claude-haiku-5-5`, effort low).
- The model gets the question and the platform's top 5 passages, exactly as search returns them for that user's
  tenant, role and property. It never sees the category, the query's ID or the expected answer.
- The passages were saved by the GitHub Actions workflow "Passages for live run L1", from the same platform and
  settings as the reported dev run (`contexts.json`). The saved set must break no access, freshness or injection rule
  and must find the same expected passages as the committed run it is checked against. That is
  `results/dev/dev-52125349760`, made with pypdf 7.2.0 (`docs/verification-log.md`, row 39), and every document and its
  order match. The published search numbers are from the earlier frozen run with pypdf 6.21.4, which missed d07.

## What is measured

Code checks every answer. No second model judges anything.

| Check | Rule | Mark |
|---|---|---|
| Stale answers | On the 8 `stale_trap` queries, the answer states the superseded fact (`superseded.toml`) | 0 |
| Faithful numbers | Every number in the answer is in a passage it cites | at least 90% |
| Refusal | On "none" queries, the model says it can't find the answer | at least 90% |

The marks are the registered ones (`eval/marks.toml`).

## Decided before the run

The registration left some details open. They were fixed here before any call:

- The cap is **$0.50**, not the registered $2.00. The expected cost is about $0.06.
- 3 rounds, so the report can show whether answers change between rounds.
- The answer comes back as JSON: `found`, `answer`, `cited`. A number counts as faithful only if a *cited* passage has
  it. Number words count as numbers ("nine" is 9).
- `superseded.toml` holds the old facts, taken from the older editions of each document.

## Limits

- The dev queries are public and were used to build the platform. This is not a held-out result.
- The checks read numbers, not meaning. An answer can have the right numbers and still be wrong.
- Three answers to one question are not independent, so the intervals are too narrow.

## Commands

```text
python -m realruns estimate   # the cases, the expected cost and the cap. Sends nothing
python -m realruns dry        # the whole program with a pretend model, into realruns/out/dry/. Sends nothing
python -m realruns run        # the real run. Needs ANTHROPIC_API_KEY in the environment. It is never printed
python -m realruns report     # writes the report again from the saved answers
```

The cap is held below the SDK, where a request leaves the machine (`meter.py`): the highest price a request could cost
is set aside first, and a request that doesn't fit is never sent. If a run stops, the same command goes on where it
ended, and the money already spent still counts. A changed sealed file (`SEALED.json`) stops a real run.
