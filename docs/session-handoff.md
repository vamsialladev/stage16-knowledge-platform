# Session handoff

> Stage 16 of a simulated hotel-group engagement. Synthetic personal data; public-domain regulations.
> Updated 2026-12-08. **Stage 16 complete** (see "Stage 16 complete" below).

## Decisions waiting for the owner (with my recommended answer)

| # | Decision | Recommended answer | Why it is yours |
|---|---|---|---|
| 2 | **Pass marks** in `eval/marks.toml` (merged before any code): recall@5 ≥ 0.75 on dev; at least +10 points over the naive baseline with the paired 95% CI above zero; leaks, stale results, PII in results, unflagged injections, deletion canary hits and text on spans all 0; PII recall ≥ 0.95; query p95 ≤ 800 ms; freshness p95 ≤ 5 min | Accept as registered. A missed mark is reported as FAIL, never moved | They define "pass" |
| 4 | **"Answer with Claude" in the Explorer** and **live run L1** (answer-level checks, $2.00 cap) | Leave both off until Phase 2 results are in; then L1 first | Spend and a key you set |
| 6 | **"Newest edition wins."** Many health departments adopt Food Code editions years late; the platform serves the newest edition only (ADR 0006) | Accept for this stage and state the limit in the README; a per-tenant edition pin is Roadmap | It changes which answer a kitchen gets |
## Answered by the owner

| # | Decision | Owner's answer (2026-12-04) |
|---|---|---|
| 1 | Where the held-out run happens (ADR 0010) | **Approved, in the private repository only, ONE run**, after the configuration is frozen (A52 and the A53 amendment merged, then frozen here with a commit hash). This repository gets only the set hash, the frozen-config hash and the final scores, never the held-out items. No tuning after seeing held-out results; anything learned goes to the Roadmap |
| 7 | How O1 (query p95 ≤ 800 ms) is measured from here (log 30) | **Approved: keep the 800 ms mark and fix the job**, recorded as the dated amendment A53 below, before any held-out run. The pre-declared depth rule (A47) decides the depth, not the owner. If it picks depth 10, report the cost plainly (recall@5 0.923 → 0.904, one more miss: d29); if depth 10 would break any other pre-registered mark or gate (recall, S1–S5, privacy), stop and ask: no trading one mark for another. Record the runner's CPU model with every O1 result; a run on a runner more than 25% slower than the reference is marked INVALID-RUNNER and run again once, never silently dropped; the verdict uses the worst valid run. A planted-bug test proves the check fails when the VACUUM/benchmark step is skipped or when the sweep and the verdict run in different jobs |
| — | Merges | Merge #11 and #12 once every check passes (no force-push, no admin override). Spend unchanged: $2 L1 cap, everything else $0 |
| 8 | No valid O1 run after A53's one re-run (log 31: two AMD EPYC 7763 runners, 194.7 and 198.9 ms) | **Approved (2026-12-05): up to 4 more O1 attempts, 6 in all**, under the rules in amendment A53.1 below. Merge #13 once every check except O1 is green and the O1 result is recorded under A53.1 rules 2–3 (no admin override, no force-push). The two merge commits without trailers (`0037a67`, `37b659e`) stay as they are. After the freeze (commit hash recorded): the held-out set once in the private repository, hashes and scores only, no tuning afterwards; then the M4 drafts. Spend unchanged |
| 9 | The A47 rule picked depth 15 in the first valid O1 run, and the A52 gate would fail on d29 (log 32) | **Approved (2026-12-05): depth 15, and d29 as ONE named waiver in the dev gate** (amendment A54 below). Before freezing, measure the dev marks at depth 15 (Q1, H1, H2, S1–S5); if any fails, stop and ask, do not freeze. Then freeze (config and commit hash in this handoff, merged through a pull request), run the held-out set once in the private repository with `--commit`, publish only the set hash, the frozen-config hash and the scores; no tuning afterwards. Stop and ask if private Actions minutes would pass 1,900. Then the M4 drafts (memo, README, VIDEO_SCRIPT) |

| 3, 5 | Phase 3: Explorer hosting, the site case study and card (owner's Phase 3 brief) | **Approved (2026-12-06): publishing once every check passes.** The Explorer on Streamlit Community Cloud ($0) is built only from stored results of the real runs (dev, O1 attempts 1–3, held-out scores and hashes), every figure with a Source button quoting its file and log row, labelled "stored results from real runs" with run ids and dates; no sealed held-out items, no secrets, no live model calls; tests and planted bugs (a figure without a source fails; a sealed item in the app data fails). Public snapshot exported from the private store through a pull request, gitleaks clean, only hashes for sealed data; CI-heavy work in the public repository; stop and ask if private Actions minutes would pass 1,900. Video re-scripted over the Explorer with video-kit at `2691182` or later (−16 LUFS ±1, ≤ −1.0 dBTP, captions, labelled AI-narrated), stating both sides of O1. Case study in the Stage 9–13 format with Live links, Lighthouse in CI, merged once every check passes. Three résumé bullets in `docs/RESUME-BULLETS.md`. Every claim checked against the repository before merge. Local branches `m3-depth15` and `m4-docs` stay; nothing deleted. Spend unchanged |

### Decided while owner away (Phase 3)

- **What "public snapshot" means here.** This repository has been public from the start; the only private data is
  the sealed held-out set in the store repository. So the snapshot is what leaves the store: the held-out summary
  (aggregates and hashes, merged by pull request #17) and the Explorer's data built on it. Guards on both sides: the
  Explorer's `snapshot_problems()` in public CI (no held-out ids, sealed sources or per-query files), and
  `scripts/check_public.py` in the store (store pull request #2, `a41df42`), which searches every public commit for
  each sealed question's text; run 2026-12-06: 0 places in 75 commits.
- **The Explorer replaces ADR 0015's live search** with stored results (ADR 0017), as the brief asks; live search
  from a snapshot is Roadmap.
- **Every figure needs a log row**, even where a stored file holds the number, so each figure carries a run and a date.

### Frozen configuration (2026-12-05, before the held-out run)

| What | Value |
|---|---|
| `config/platform.toml` SHA-256 | `d6926fa91d9c6e0b314ca603ed8c6b83bc21d253bc5a1a94abe6a81aec078a49` (in `eval/frozen_config.sha256`) |
| Code and configuration frozen at | commit `8d605eca43903e997c3d88f20db24ca40da9a91f` (PR #15 merged: depth 15, d29 waiver) |
| Dev marks at that configuration, measured | log 33: Q1 0.904, H1 +0.231 (CI +0.115 to +0.346), H2 +0.3, S1–S5 all 0; dev gate PASS |
| Held-out run | once, in the private repository, on the merge commit of the pull request that adds this section and `eval/frozen_config.sha256` (it changes no code and no configuration); `score_heldout.py` refuses any other configuration |
| Held-out set | `heldout_queries.jsonl`, SHA-256 in `eval/sealed.sha256` (40 queries; labels check: 33 answerable, 7 none, 0 problems) |
| Held-out result (2026-12-06, log 34) | Run once, private Actions run 47583405451, on `3132fac` (PR #16, the freeze record); every registered mark PASS: Q1 0.879 (CI 0.758 to 0.970), H1 +0.182 (CI +0.061 to +0.333), H2 +0.2, S1–S5 all 0. Set `7027539c…`, config `d6926fa9…`. Summary only: `results/heldout/heldout-47583405451/summary.json` |

Nothing is tuned after the held-out result is seen; anything learned goes to the Roadmap.

### Amendment A54: rerank depth 15 and one waiver in the dev gate (2026-12-05, owner decision 9)

1. `config/platform.toml`: rerank depth 20 → 15, picked by the pre-declared A47 rule in the O1 verdict run
   (attempt 3, Actions run 47520292589, Intel Xeon 6975P-C, benchmark 104.8 ms).
2. The dev gate (`scripts/dev_gate.py`) waives exactly one query, **d29**, citing owner decision 9 and that verdict
   run (worst valid p95 714.5 ms), and records the cost: **recall@5 0.923 → 0.904**. The baseline (run
   47436415264, depth 20), the 0.846 recall floor and every other check are unchanged.
3. Planted bugs prove: losing any query other than d29 still fails; a waiver without an owner-decision reference
   fails; a waiver matches only the exact id d29, never a pattern.
4. Public wording states both sides: **"O1 PASS at depth 15 (worst p95 714.5 ms on a valid runner); this costs one
   retrieval miss (d29, a property query); depth 20 measured 970.3 ms."** Roadmap: recover d29 with a faster
   reranker at depth 20.

### Amendment A53.1: further O1 attempts (2026-12-05, owner decision 8; recorded before the next push)

1. Every attempt is kept in `results/o1/` and in the verification log, valid or not. The runner check runs before
   any query is timed; no attempt may be re-run or dropped for any other reason.
2. The first VALID run is the verdict run; the pre-declared depth rule (A47) then picks the depth. No more attempts
   after a valid one.
3. If all 6 attempts are INVALID-RUNNER: O1 is **"not measured"**, the configuration is frozen at depth 20, and the
   public wording also says plainly that on the slower runners P's p95 was about 1,186–1,450 ms against the 800 ms
   mark (information only, not a verdict). No wording may imply O1 passed.
4. The O1 job runs only by manual trigger (`workflow_dispatch`, `.github/workflows/o1.yml`), never on a push or a
   pull request, so docs or code pushes do not use up attempts; a test holds the trigger. GitHub dispatches only
   workflows that exist on the default branch, so `o1.yml` reaches `main` first in a pull request of its own (it
   adds nothing that runs by itself); the attempts are dispatched on PR #13's branch, and #13 merges after the
   result.
5. Actions minutes are estimated before each attempt; if the O1 attempts plus the 45–60 minute held-out run would
   exceed the remaining private or public allowance, stop and ask.
6. Attempts 1 and 2 (run 47472542689) count toward the 6.

### Amendment A53 to pre-registration 001: how O1 is measured (2026-12-04, owner decision 7)

Dates in the verification log are UTC (the runs behind this amendment started 2026-12-05 UTC); this amendment
carries the owner's date.

- **The mark is unchanged:** O1 query latency p95 ≤ 800 ms, worst of three runs of the 62 dev queries
  (`eval/marks.toml`).
- **The change is measurement hygiene only:** (a) `VACUUM ANALYZE` and a CPU benchmark check (the fixed reranker
  benchmark in `scripts/bench_env.py`) right before every timing; (b) the rerank-depth sweep runs in the same job,
  on the same runner, as the verdict (`scripts/o1_job.py`, CI job "O1 latency (sweep and verdict in one job)").
  The pre-declared A47 rule picks the depth from that sweep; the verdict times that depth three more times.
- **The reason is the runner variance shown in PR #11:** the same benchmark took 108 ms on an Intel Xeon Platinum
  8573C and 169 ms on an AMD EPYC 9V74, and depth 20 measured 561 to 1,176 ms p95 depending on the job (log 30).
- **All earlier O1 FAIL runs stay in the record unchanged:** 3,000 ms (log 25), 1,274 ms (log 28), 1,280.6 ms
  (log 29), 1,186.5 ms (log 30).
- **Runner check:** reference benchmark p50 108.6 ms (Intel Xeon Platinum 8573C, Actions run 47464316825). A runner
  whose benchmark p50 is above 135.8 ms (25% slower) is INVALID-RUNNER: a verdict run is kept in the report,
  marked, and run again once; a runner invalid at the start of the job fails the job with exit 3 and the job is
  re-run once. The verdict uses the worst valid run, with the CPU model named. No valid run left: the owner is asked.
- **Proof:** planted bugs make the O1 check accept a timing without the VACUUM or benchmark step, or a sweep from a
  different job than the verdict; each is caught (`tests/test_o1_job.py`, `tests/mutations.toml`).
- **Effect on the dev evaluation:** its P latency is still measured and reported as information; it no longer gives
  the O1 verdict.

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
| A49 | **Rerank depth 30 → 20** in `config/platform.toml`, by the A47 rule applied to sweep 2 (log 27): worst-run p95 561 ms, recall@5 0.923 and MRR@10 0.848, the same as 30. The registered default (30) stays in code and in the test. The sweep gains a no-rerank row on the same database, and every dev report lists its missed queries per system. *Decided while owner away* (the rule picks; you can overrule it) | Reranking only the top 5 cannot change which 5 come back, so depth 5 (0.846) should equal no-rerank (0.865 in the dev reports). The two came from different databases. The same-database row settles whether that is index-build variation (HNSW levels are random) or something in the code. The O1 verdict comes from the dev-evaluation job with depth 20, not from the sweep |
| A50 | Two name rules, designed only from the seed-17 misses (CI run 47453910724: 268/289, 92.7%, with NER): a name between a contact verb and that person's own phone number or address ("Call … at (773) 555-0128": 9 misses), and a name that opens a sentence before said / says / told / asked ("Paulina said …": 6 misses). Six names the small model misses in other sentences are left. Seed 16 is scored by this pull request's CI run, **once**, and reported whatever it shows; no detector change follows from it. No new template set was written as a hold-out. A unit test that used seed 16's first 32 records (rules only) showed lone first names 2/2 after the change; the test now uses seed 17, and nothing was changed because of it. *Decided while owner away* | Each rule needs strong evidence (a phone number or address, or a sentence start before a reporting verb) and passes the same ordinary-word filter, so over-redaction of the public documents stays visible in the Ingest job's counts. A template set written now by the same author, after seeing the misses, would not be independent; a real check needs templates or records from someone else (outside testers or a second labeller, as in Stage 3). Both seeds share the templates, so seed 16 measures the same sentence shapes (A31's limit stands) |
| A51 | **O1 stays FAIL on record (1,274 ms, log 28).** No further depth change and no change to how O1 is measured until the cause of the sweep/evaluation gap is measured. Every timed job now records the runner's CPU model and count and a fixed reranker benchmark (20 synthetic passages, `scripts/bench_env.py`): the dev evaluation at the start and after the platform modes, the sweep at start and end, the Search job at start. *Decided while owner away* | The rule (A47) chose depth 20 from sweep timings, but the registered measurement runs in another job where the same reranker is about twice as slow. Two explanations predict different benchmark numbers: different hardware (the benchmark differs between jobs from the start) or contention inside the evaluation job (it starts equal and drifts). Picking a smaller depth or a P-only measurement now would be choosing the setup after seeing the result |
| A52 | **Dev regression gate** (`scripts/dev_gate.py`, a CI step after the dev evaluation; PR #12): against the committed baseline `results/dev/dev-47436415264`, the platform fails the gate on any safety count above 0, on any answerable query that the baseline found and the new report does not (one lost query is enough), or on recall@5 below the baseline's 95% CI low (0.846). Rule written before the gate ran on any new report; latency is not gated here (O1 has its own job). *Decided while owner away* | P's per-query results were identical in every run and every database build so far (logs 25 to 28), so a single lost query is a real change, not noise. A threshold on recall alone would let a 2-query regression through (the Stage 3 lesson: an interval alone missed a 2-case regression). The gate is what makes "frozen" mean something before the held-out run |
| A53 | **O1 measurement amendment** (owner decision 7, 2026-12-04; full text under "Answered by the owner"): the mark is unchanged; `VACUUM ANALYZE` and the CPU benchmark check before every timing; sweep and verdict in one job; CPU named with every result; INVALID-RUNNER above 135.8 ms, run again once, never dropped; worst valid run decides. The dev evaluation's P latency becomes information only | Runner variance (PR #11) made the verdict depend on which machine a job landed on. A depth chosen by the rule on one machine and judged on another measures the machines, not the platform |
## Status in one line

Phase 1 merged (pull request #1, `574f49b`); M1 part 1, the ingest pipeline, merged (pull request #2, `47ff39d`);
nine CI checks required on `main`. M1 part 2 (Postgres store, versions, NER, folder watcher, docker-compose) merged
(pull request #3, `0a3af54`). M2 merged: retrieval core (#4, `f072ac8`), API, keys, traces, container and deletion
proof (#5, `5cd29a4`; forget 3/3 with 0 canary hits). M3 part 1, the dev harness, merged (#6, `79d2889`). **First
dev run, untuned (verification log 25): recall@5 0.923, +0.250 over B0 (CI +0.135 to +0.365), every safety mark 0;
latency p95 3,000 ms against 800: FAIL.** M3 part 2 merged (#7, `ee1ea83`): watcher fix (A43); **O2 ingest p95
0.49 s and O3 freshness p95 55.9 s, both PASS** (log 26); thirteen checks required. Latency tuning (PR #8, log 27):
keyword p95 606.6 → 19.6 ms (per-call planning, A48); rerank depth 20 by the pre-declared rule (A49), sweep p95
561 ms at recall@5 0.923. PR #8 merged (`164582c`). **Dev evaluation at depth 20 (log 28): p95 1,274 ms, O1 FAIL**;
the reranker is about twice as slow there as in the sweep. PR #9 merged (`c3b4ba9`, seed-17 PII tuning run). PR
#10 merged (`76b9a3d`): **PII recall on seed 16, scored once: 279/289 = 96.5%, PASS** (log 29). PR #11 merged
(`813a712`): runners differ (Intel 108 ms vs AMD 169 ms on the fixed benchmark); O1 FAIL on record. **Owner
decisions 1 and 7 answered (2026-12-04):** amendment A53 (O1 sweep and verdict in one job, with VACUUM and a runner
check); dev regression gate A52 (PR #12). PR #12 merged (`cd5867c`). O1 attempts 1 and 2 INVALID-RUNNER (AMD EPYC 7763, log
31); owner decision 8 (A53.1): up to 6 attempts, manual trigger only (`o1.yml`, on `main` via PR #14, `9a9886b`).
**Attempt 3 valid (Intel Xeon 6975P-C): the rule picked depth 15, O1 PASS at depth 15 with a worst valid p95 of
714.5 ms; depth 20 measured 970.3 ms (log 32).** PR #13 merged (`d8fce61`). **Owner decision 9 (A54): depth 15,
d29 waived in the dev gate.** The private held-out workflow is merged in the store repository (`b63afe9`) and run once (Actions run 47583405451).
PR #15 merged (`8d605ec`): **every dev mark measured at depth 15 PASS (log 33)**. **Configuration frozen:**
`d6926fa9…` at `8d605ec`. PR #16 merged (`3132fac`). **Held-out set scored
once (log 34): every registered mark PASS** (Q1 0.879, H1 +0.182 with CI low +0.061, H2 +0.2, S1–S5 all 0); only
the summary and hashes are published. M4 drafts: README, DECISION_MEMO, VIDEO_SCRIPT (with ARCHITECTURE and
SECURITY from #13). **Phase 3 approved (2026-12-06).** Store PR #2 merged (`a41df42`): sealed question text in the
public history, 0 places in 75 commits (log 36). PR #18 merged (`b38c7d4`): the Explorer from stored results,
468 tests, 91% coverage, planted bugs 74 of 74 (log 35). Phase 3 results PR #19: log rows 35–37, résumé bullets,
the video script over the Explorer, and a fix found on the local server (the Explorer cached the log for the life
of the process; now re-read when it changes: 469 tests, planted bugs 75 of 75, log 37); merged (`bcea959`). **The
owner deployed the Explorer on Streamlit Community Cloud (2026-12-06); live and checked (log 38).** Site PR #53
merged (`6effd42`): the case study, card and AI-narrated video on vamsialla.com. The live links are in the README.
Spend $0.

## Stage 16 complete (2026-12-06; finishing touches 2026-12-08)

Simulated client engagement for a fictional hotel group; synthetic personal data; no production users.

**Live**

| What | Link |
|---|---|
| Results Explorer (stored results from real runs; no model, key or sign-in) | https://stage16-knowledge-explorer.streamlit.app/ |
| Case study | https://vamsialla.com/projects/knowledge-platform.html |
| Demo video (1:29, AI-narrated, captions) | https://vamsialla.com/videos/knowledge-platform-demo.mp4 |
| Public repository | https://github.com/vamsialladev/stage16-knowledge-platform |
| Verification log (every number) | [verification-log.md](verification-log.md) |

**Results (each from its log row, or the stored file the row names)**

- Held-out, 40 sealed queries scored once (log 34): Q1 recall@5 0.879 (CI 0.758 to 0.970) against 0.697 for the
  naive index; H1 +0.182 (CI +0.061 to +0.333); H2 +0.2; S1 to S5 all 0; every registered mark PASS.
- Dev at the frozen configuration (log 33): recall@5 0.904, H1 +0.231, every safety count 0.
- O1 (log 32): PASS at rerank depth 15, worst valid p95 714.5 ms; the cost is one retrieval miss, d29 (dev
  recall@5 0.923 → 0.904); depth 20 measured 970.3 ms. Attempts 1 and 2 were refused as slow runners (log 31). The
  held-out job's p95 of about 2.7 s came from a slow private runner and is information only.
- Quality (log 37): 469 tests, 1 skipped, 91.44% coverage; planted bugs 75 of 75 across 39 guards.

**Hashes and merges**

| Item | Value |
|---|---|
| Frozen configuration | `d6926fa9…` at `8d605ec` (PR #15); freeze merged in PR #16 (`3132fac`) |
| Sealed set | SHA-256 `7027539c…`; scored once in the store, Actions run 47583405451 (store commit `b63afe9`) |
| Public-history check (store PR #2, `a41df42`) | Re-run 2026-12-06 after PR #20: 0 places in 85 commits; 1 summary naming the set's hash |
| Explorer | PR #18 (`b38c7d4`); results and cache fix PR #19 (`bcea959`); live links and log 38 PR #20 (`7588c27`) |
| Site | vamsialla.com PR #53 (`6effd42`) |
| Video | rendered with video-kit at `2691182` or later: -16.2 LUFS, true peak -1.7 dBTP |
| Résumé bullets | Shorter versions, log rows in brackets, plus the simulated-engagement line: PR #22 (`1b4ca13`); runner variance stated as about 1.9× (the logged 194.7 and 198.9 ms against 104.8 ms, 1.86× to 1.90×): PR #23 (`1a97f58`) |
| Release | `v1.0.0` (2026-12-08): version 1.0.0 in `pyproject.toml` and the package; CHANGELOG section 1.0.0 |
| Repository card | Website https://vamsialla.com/projects/knowledge-platform.html; topics ai-engineering, evaluation, forward-deployed-engineering, llm, python (as Stages 12, 13 and 15), plus rag, hybrid-search, pgvector |
| GitHub profile | Stage 16 listed first under "Newest" (profile PR #4, `ae58772`); sixteen stages, thirteen with a live demo. Stages 14 and 15 are not published yet, so they are not listed |

**Live checks (2026-12-06, after PR #20)**

- Explorer: status API 5 (up), viewer auth off; the app loads, not a sign-in page. Source buttons checked
  live: rows 34, 32 and 37 (log 38), then rows 34, 33 and 31 after the PR #20 redeploy; each shows its row, run
  and stored file, and the stored-file links answer 200.
- Case study, video and Projects page: 200. Links on the case study: 33 of 34 answer 2xx; LinkedIn answers
  automated checkers with 999 (excluded from every link check for that reason) and loads in a browser.
- gitleaks on `main` at `7588c27`: passed (Secret scan workflow).
- Lighthouse on the live site (vamsialla.com Actions run 47696274387, mobile, median of 5): case study
  `knowledge-platform` 100 / 100 / 100 / 100 (performance, accessibility, best practices, SEO), CLS 0; every
  live page in that run scored 100 in all four.

**Spend:** $0 when Stage 16 closed; $0.0386 for live run L1 on 2026-12-27, started by the owner with their own key. Every heavy run used GitHub Actions in
the public repository ($0); the held-out job ran once in the private store.

**Secrets:** none in either repository's Actions secrets or variables, no deploy keys, none in the Explorer.
Local only, in the owner's `.env` (names from `.env.example`): `POSTGRES_PASSWORD`, `KP_DATABASE_URL`,
`KP_KEY_A_GUEST_APP`, `KP_KEY_A_STAFF_APP`, `KP_KEY_A_HR_APP`, `KP_KEY_B_APP`, `KP_KEY_PLATFORM_ADMIN`,
`KP_TRACE_SALT`. They serve the local Docker stack only and are not needed unless it runs again. Nothing deleted.

**Open roadmap**

- Recover d29: a faster reranker so depth 20 fits under the 800 ms mark (depth 20 measured 970.3 ms).
- Run O1 on a pinned machine (a fixed runner type or a self-hosted runner), so the verdict does not depend on
  which CPU a job lands on.
- Live search in the Explorer from a hash-checked index snapshot (ADR 0017). Live run L1 is done (2026-12-27,
  verification log 40, $0.0386); the "Answer with Claude" mode stays off.
- The owner's own-voice video replaces the AI narration (`docs/VIDEO_SCRIPT.md`); until then the video stays
  AI-narrated and labelled. This is the only item the owner left open (2026-12-08); the LinkedIn post was skipped.

**Branches kept (nothing deleted):** `m3-depth15`, `m4-docs` and every other local branch as they are; the site
branch `feat/stage16-knowledge-platform` and its worktree `portfolio-stage16`.

## Where everything is

| What | Where |
|---|---|
| Public repository | https://github.com/vamsialladev/stage16-knowledge-platform |
| Private store (sealed held-out) | https://github.com/vamsialladev/stage16-knowledge-platform-sealed (owner only) |
| Plan, pre-registration, marks | [plan.md](plan.md), [eval/preregistration.md](../eval/preregistration.md), [eval/marks.toml](../eval/marks.toml) |
| Data cards, catalogue | [datasets.md](datasets.md), [data/catalog.toml](../data/catalog.toml) |
| Threat model, ADRs, SLOs, runbooks, governance | [threat-model.md](threat-model.md), [adr/](adr/), [slos.md](slos.md), [runbooks/](runbooks/), [governance.md](governance.md) |
| Verification log | [verification-log.md](verification-log.md) |
