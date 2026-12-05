# Session handoff

> Stage 16 of a simulated hotel-group engagement. Synthetic personal data; public-domain regulations.
> Updated 2026-12-04.

## Decisions waiting for the owner (with my recommended answer)

| # | Decision | Recommended answer | Why it is yours |
|---|---|---|---|
| 1 | **Where the held-out run happens.** Plan: a manually triggered workflow in the private store repository, which checks out this public repository at the frozen commit; about 15 private Actions minutes, once (ADR 0010) | Yes. It keeps the sealed set out of public CI and off the laptop | Private Actions minutes are account-wide |
| 2 | **Pass marks** in `eval/marks.toml` (merged before any code): recall@5 ≥ 0.75 on dev; at least +10 points over the naive baseline with the paired 95% CI above zero; leaks, stale results, PII in results, unflagged injections, deletion canary hits and text on spans all 0; PII recall ≥ 0.95; query p95 ≤ 800 ms; freshness p95 ≤ 5 min | Accept as registered. A missed mark is reported as FAIL, never moved | They define "pass" |
| 3 | **Explorer hosting.** Streamlit Community Cloud from a hash-checked index snapshot (about 5–8 MB) that CI builds and commits by pull request | Yes, as in Stages 1–3. You click deploy; I give the steps | A new public app |
| 4 | **"Answer with Claude" in the Explorer** and **live run L1** (answer-level checks, $2.00 cap) | Leave both off until Phase 2 results are in; then L1 first | Spend and a key you set |
| 5 | **The site case study and card** | I prepare them as a pull request on my own branch of the site repository (merged with `main` first, never force-pushed); you approve the merge | Publishing |
| 6 | **"Newest edition wins."** Many health departments adopt Food Code editions years late; the platform serves the newest edition only (ADR 0006) | Accept for this stage and state the limit in the README; a per-tenant edition pin is Roadmap | It changes which answer a kitchen gets |

## Answered by the owner

None yet.

## Decided while owner away (routine; recorded so they can be reversed)

| # | Choice | Reason |
|---|---|---|
| A1 | Public repository `stage16-knowledge-platform`; private store `stage16-knowledge-platform-sealed`, cloned at `C:\projects\project1\stage16-knowledge-platform-sealed` | Names tie both to the stage; the clone sits beside, not inside, this repository |
| A2 | Git identity: the noreply address, as in Stages 10–14 | Keeps the personal address out of commit metadata |
| A3 | Real documents: FDA Food Code 2022 and 2017, CDC MAHC 2024 and 2023, DOJ ADA hotel brief, FTC fees-rule FAQ | Hotel-relevant, public domain, and two real edition pairs for the version tests. OSHA pages tried returned 404 |
| A4 | Food Code 2017's effective date recorded as `2017-01-01` | The FDA page gives the edition, not a day; only the order matters |
| A5 | HTML pages are pinned by the hash of the raw page | Fetched twice on 2026-12-04 with identical hashes; a change stops the fetch (risk listed) |
| A6 | The six documents (about 19 MB) were fetched once on the laptop to write and check the gold labels | Labels need the real text. No model, database or benchmark ran on the laptop |
| A7 | A second fictional tenant ("Lakeview Inn") with two documents | Cross-tenant isolation needs another tenant to leak from |
| A8 | Five roles (guest, staff, manager, hr, security) with **no hierarchy** | Deny by default: a manager is not automatically an HR reader |
| A9 | Stage 1's documents copied unchanged; its front-desk notes marked `trust = external` | They contain a pasted guest email with a planted instruction |
| A10 | Lone staff first names in the front-desk notes count as personal data in the PII mark | In a staff note they identify a person; it makes the mark harder, not easier |
| A11 | CI runs on pull requests and on pushes to `main` | Public repository: Actions minutes are free |
| A12 | Gold spans are matched as alphanumeric token runs | PDF extraction mangles degree signs and line breaks; the rule is registered and unit-tested |
| A13 | Held-out queries: 40 (33 answerable, 7 "none"); dev: 62 (52, 10) | Counted after writing; every span checked present |
| A14 | The six public-domain documents (about 18 MB) are committed in `data/public/raw/`; CI verifies hashes and never downloads | FDA answered a CI runner with 401 in run 47415106141, a run after serving the same file; results must not depend on an agency's bot filter |
| A15 | HTML pages are stored only as their `<main>` text (`<id>.txt`) and pinned by that file's hash; PDFs by bytes (supersedes A5) | The FTC page's bytes change on every render (Drupal view ids); its raw page also holds a public Drupal `theme_token` that the pre-push gitleaks hook blocked. Storing the text removes it. **No gitleaks exception was added**: an allowlist would weaken a gate, which is yours to approve |
| A16 | pypdf `~=6.21.4` instead of 6.19 | pip-audit: 18 advisories against 6.19.0; labels re-checked, all present |
| A17 | A project `.venv` on the laptop for quick checks | Keeps this stage's pins out of the shared Python used by other stages |
| A18 | M1 is split into two pull requests: the pure ingest pipeline first (no database, no model), then Postgres, versions, the NER name finder and docker-compose | Small PRs; the first can be fully tested on the laptop and in CI without services |
| A19 | Quality check Q1 applies the 200-characters-per-page floor to PDFs only; other formats fail under 20 characters | The 2024 Beach Resort policy is a real, valid 150-character document; ADR 0009 describes Q1 as the PDF text-layer check, and the plan's "empty or near-empty" covers the rest |
| A20 | PDF running headers and footers are removed at parse time (lines at a page's top two or bottom one that recur on 3+ pages, digits ignored) | Otherwise "2024 MAHC CODE 4.0 Design ..." on every page looks like a section heading. Known cost: a body line that sits at a page edge on 3+ pages is also removed; measured by gold-span reachability in CI |
| A21 | PII name rules use role and title cues; "Guest" is **not** a cue | It matched "Guest Handbook", "Guest Rewards", "Guest Credits" on the hotel documents. The rules were written after reading these same documents, so their 20/20 on the planted values flatters them; the NER model and generated records (next PR) are the fairer test |
| A22 | A capitalised candidate name that the same document also writes in lowercase is treated as an ordinary word; phone separators never cross a line break; a public document that trips the high-PII warning fails the ingest report | The first full-corpus CI run redacted 435 ordinary words on the MAHC as names and matched table columns as phones (verification log 16–17). Known cost: a person whose name is also a common word in the same document ("Mark", "Rose") is missed by the rules; the NER model is the second line |
| A23 | Names beyond the rules come from spaCy `en_core_web_sm` 3.8.0 (MIT, 12 MB, CPU), installed from its release wheel pinned by the published SHA-256; CI only | ADR 0007 asks for "a small open NER model"; spaCy's small English model is the common choice and needs no PyTorch. Measured on 200 generated records (seed 16), whose templates were written before the model ran; half carry no cue word |
| A24 | Forgetting the current version makes the newest remaining version current again | Follows "newest effective date wins" (ADR 0006). A data owner who wants no version served forgets them all; the runbook says so |
| A25 | "Current" = newest effective date that is not in the future, recomputed in the ingest transaction and on every poll | A version dated tomorrow becomes current within one poll interval (60 s) of midnight |
| A26 | Store and NER tests run against a Postgres 17 + pgvector 0.8.7 service container in CI (password `postgres`, localhost only, not a secret); the laptop skips them | Plan section 8 and the standing order: no Docker stacks on the laptop without "machine is free" |
| A27 | The NER name model runs on every tenant document and never on the six public government documents; the rules (emails, phones, cards, cue-word names) run on all | With the model on, the Food Code 2022 lost 611 words, led by "Listeria" (85), journal abbreviations and citation authors (CI run 47424697749). Those names are already published; removing them protects no one and hurts food-safety search. Reversible: one line in `pipeline.names_for` |
| A28 | Queries get BGE's published retrieval instruction ("Represent this sentence for searching relevant passages: "); passages get none. In `config/platform.toml`, so it can be tuned on dev only | The model card recommends it for short queries against passages; FastEmbed's own description says prefixes are "not so necessary". Measured on dev in M3 (with and without), frozen before held-out |
| A29 | pgvector HNSW index with `hnsw.iterative_scan = strict_order` and `ef_search = 100` for the vector leg | Pre-filtering with HNSW can return fewer than 50 rows when the access filter is selective (ADR 0004 trade-off). The parity test compares Postgres with an exact NumPy scan on every dev query |
| A30 | Search results cached 60 s per (query hash, principal, mode, k); query vectors cached by hash; both cleared on every ingest, refresh and forget | Repeated Explorer queries; no query text kept as a key. The 60 s expiry bounds staleness under the 5-minute freshness mark even if a clear were missed |
| A31 | PII recall is 92.0% with NER on the 200 generated records (seed 16), below the 0.95 mark. Any detector work is tuned on a **new** generated set (seed 17) only; seed 16 is scored again once, at M3, and reported whatever it shows | Seed 16 has been seen, so tuning on it would flatter the score. Honest limit: both seeds share templates, so seed 17 is a weak hold-out |
| A32 | FastAPI's own OpenTelemetry integration is switched off; the API makes its spans itself through `telemetry.py`'s attribute allow-list | FastAPI 0.165's built-in tracing crashed with OpenTelemetry 1.46 (`get_logger` signature) and puts `url.query` on spans, which would break S7 (no query text on spans). One allow-list is easier to prove than two |
| A33 | `DELETE /v1/documents/{id}` forgets the whole family by default (ADR 0008); `scope=version` forgets one version and the newest remaining one becomes current (A24) | A deletion request is about content, and older editions usually hold the same personal data. The narrower option is explicit |
| A34 | A "Container (API)" CI job builds the image and starts database + API + Jaeger 2.23.0 with throwaway random keys, then checks health, a 401 and a bound search; ports bind to 127.0.0.1 only | Proves the compose file and Dockerfile on every pull request without running Docker on the laptop (plan section 8) |
| A35 | The embedding model is reported as what actually runs: FastEmbed's `BAAI/bge-small-en-v1.5` is Qdrant's quantized ONNX export (`Qdrant/bge-small-en-v1.5-onnx-Q`); the reranker is `Xenova/ms-marco-MiniLM-L-6-v2` (ONNX). File hashes are logged by `search_smoke.py` | The quantized build can score differently from the original PyTorch model; published scores for bge-small are not ours to quote |
| A36 | The real-model search and the forget proof run in their own CI job ("Search and forget (real models)", 60 minutes); the Ingest job keeps parsing, PII and the Postgres load | The first real-model run took 28 of Ingest's 30 minutes (embedding: 1,012 s). The embed time is now split into model and database time to find the cost before tuning anything |
| A37 | B0 embeds queries with the same BGE query instruction as the platform | The registration says "the same model"; one difference fewer, so the gap measures the platform's features. A naive team that skipped the instruction would score lower, which would flatter the platform |
| A38 | Every system is asked for 10 results (MRR@10 and nDCG@10 need them); recall@5 and every safety metric use the first 5 | Ranking is deterministic and sorted once, so the first 5 of 10 are what a 5-result call returns; the reranker scores 30 candidates either way, so latency is the same work |
| A39 | p50 and p95 are nearest-rank percentiles (p95 of 62 queries = the 59th fastest); each query is timed with the platform's result and query-vector caches cleared | The registration names p95 without a method; nearest-rank never reports a value no query had. Cleared caches keep runs 2 and 3 from looking faster |
| A40 | Passage vectors are cached between evaluation runs (SQLite in an Actions cache, keyed by model and text); query vectors never are | Embedding on a runner CPU takes about 17 minutes per index. A cached vector is the model's own earlier output, so numbers do not change; query latency stays fully measured |
| A41 | The dev-evaluation job fails on any hard safety mark (S1 to S5) or any post-check removal; quality and latency marks are reported PASS or FAIL without failing CI. A regression gate against the first committed dev report follows it | Dev is where tuning is allowed; an honest FAIL must be mergeable as a recorded result. Safety marks are never traded |
| A42 | The scorer takes each returned chunk's tenant from the catalogue (oracle side), not from the platform's own field | A platform bug that mislabels a tenant cannot hide a cross-tenant leak |
| A43 | The folder watcher runs through the platform (`Platform.sync` / `Platform.watch`): after each poll, new chunks get vectors and the search caches are cleared. Two planted bugs guard it | Found while planning the freshness test: the store-only watcher (`connectors.watch`) stored new versions without vectors or a cache clear, so a document dropped in the folder was keyword-only and a cached result could outlive it by up to 60 s. The API's ingest already did both |
| A44 | O2 ingest latency: every catalogue document under 1 MB through `Platform.ingest` into an empty database, models loaded before timing, three runs. O3 freshness: one synthetic SOP family in a temporary folder, 60-second poll, 20 new versions at random moments (seed 16), lag until a search returns the new version and no older one; an empty database except for that family | The registration fixes the poll and the count, not the setup. Loading the models is a process start cost, not a per-document one. Neighbouring documents do not change when a poll picks up a file |
| A45 | The dev report shows each search stage's p50 and p95 (keyword, embed, vector, fuse, rerank, post-check) from the slowest run | The smoke runs put hybrid p95 at 3.0 to 3.5 s against an 800 ms mark; tuning must be aimed at the stage that costs the time, on dev only |
| A46 | Reports list model-file hashes as `{"sha256", "file"}` entries, hash first; the committed first dev report was re-shaped the same way before it was pushed (values unchanged, noted in the file) | The pre-push gitleaks hook blocked `"…/tokenizer.json": "<hash>"` as a generic API key (6 findings, all public model-file hashes). **No allowlist was added**: that would weaken a gate, which is yours to approve. The run's own artifact keeps the original shape |
| A47 | Latency tuning is a dev-only sweep of the rerank depth (5, 10, 15, 20, 30; `scripts/tune_dev.py`, its own non-required workflow). **Rule fixed before any sweep result:** among depths whose worst-run p95 is within 800 ms, the highest recall@5, then MRR@10, then the lowest p95; if none is within, keep 30 and report O1 as FAIL. The keyword leg is diagnosed with `EXPLAIN ANALYZE` of the slowest dev queries in the Search job | Registration 001 allows tuning the rerank depth on dev. A rule written after the table could be fitted to it. The keyword leg's p95 (825 ms) breaks the mark on its own, so both must change; plans show the cause instead of a guess |
| A48 | Two fixes found by the first sweep (run 47449691998), each with a test and a planted bug: (1) results past the rerank depth keep the fused order instead of being dropped; (2) the keyword query is planned per call (`prepare=False`). The first sweep's table is kept on record; the rule (A47) is applied to a sweep re-run after both fixes. The sweep now lists the queries each depth misses | (1) Depth 5 returned 5 of the 10 results recall and MRR@10 are scored on, so its row was wrong, not just slower. (2) `EXPLAIN ANALYZE` put the keyword SQL at 12 to 14 ms while the same call measured p95 261 to 825 ms; a generic plan after psycopg's five-run threshold is the likely cause, so the Search job now measures both settings instead of assuming. Missed-query lists show whether a recall difference between depths is the reranker or the index build |
## Status in one line

Phase 1 merged (pull request #1, `574f49b`); M1 part 1, the ingest pipeline, merged (pull request #2, `47ff39d`);
nine CI checks required on `main`. M1 part 2 (Postgres store, versions, NER, folder watcher, docker-compose) merged
(pull request #3, `0a3af54`). M2 merged: retrieval core (#4, `f072ac8`), API, keys, traces, container and deletion
proof (#5, `5cd29a4`; forget 3/3 with 0 canary hits). M3 part 1, the dev harness, merged (#6, `79d2889`). **First
dev run, untuned (verification log 25): recall@5 0.923, +0.250 over B0 (CI +0.135 to +0.365), every safety mark 0;
latency p95 3,000 ms against 800: FAIL.** M3 part 2 merged (#7, `ee1ea83`): watcher fix (A43); **O2 ingest p95
0.49 s and O3 freshness p95 55.9 s, both PASS** (log 26); thirteen checks required. Now: latency tuning on dev
(A47): rerank p95 1,864 ms and keyword p95 825 ms are the two costs. PII recall with NER 92.0% (mark 0.95, A31) is
still open. Spend $0.

## Where everything is

| What | Where |
|---|---|
| Public repository | https://github.com/vamsialladev/stage16-knowledge-platform |
| Private store (sealed held-out) | https://github.com/vamsialladev/stage16-knowledge-platform-sealed (owner only) |
| Plan, pre-registration, marks | [plan.md](plan.md), [eval/preregistration.md](../eval/preregistration.md), [eval/marks.toml](../eval/marks.toml) |
| Data cards, catalogue | [datasets.md](datasets.md), [data/catalog.toml](../data/catalog.toml) |
| Threat model, ADRs, SLOs, runbooks, governance | [threat-model.md](threat-model.md), [adr/](adr/), [slos.md](slos.md), [runbooks/](runbooks/), [governance.md](governance.md) |
| Verification log | [verification-log.md](verification-log.md) |
