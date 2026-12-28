# Changelog

All notable changes are listed here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Security

- pypdf `~=6.21.4` to `~=7.2.0` (CVE-2026-150312, memory use through a crafted PDF).
- One dated exception in the dependency audit, allowed by the owner until 2027-01-31: CVE-2026-137940 in Pillow, which
  has no fixed version. Streamlit installs Pillow for the Explorer, and nothing here uses the affected ImageMath
  division. From 2027-02-01 the audit fails on it again.

### Added

- Live run L1, measured on 2026-12-27 (real model run on synthetic data): Claude Haiku 5.5 answered the 62 dev queries
  3 times for $0.0386. Two of three registered marks pass. "No superseded rule" fails at 1 of 24 because my check was
  too broad; the score stays, and the hand reading is beside it. Results in `results/live/l1-2026-12-27/`, a new
  README section and a new Explorer tab, "Real model answers".
- `realruns/`: the program behind it (section 7 of the registration), sealed before the first call, with a $0.50 hard
  cap held in code and a dry run that calls no model.
- `scripts/export_contexts.py` and its workflow: saves the passages L1 answers from, after checking them against the
  committed dev run.

## [1.0.0] - 2026-12-08

Stage 16 complete: the platform, the sealed held-out result (log 34), the Results Explorer live on Streamlit
Community Cloud (log 38), the case study and AI-narrated demo video on vamsialla.com, and the résumé bullets.
Simulated client engagement for a fictional hotel group; synthetic personal data.

### Added

- Phase 1 plan: problem, users, naive baseline, metrics and marks, scope, milestones and caps, risks.
- Pre-registration 001: 62 dev queries, 40 sealed held-out queries (hash only), an independent scoring oracle,
  planted PII and injection lists, bootstrap statistics; pinned in `eval/pins.sha256`.
- Data: six real public-domain documents pinned by SHA-256; 23 synthetic hotel documents with a deny-by-default
  access catalogue; data cards with licences.
- Threat model with an OWASP LLM Top 10 (2025) mapping, 16 ADRs, SLOs, three runbooks, and a NIST AI RMF /
  ISO/IEC 42001 / GDPR mapping.
- CI: lint, tests with coverage, registration and sealed-set check, gold labels on the real documents, dependency
  audit, link check, gitleaks.
- Ingest pipeline (`src/kplatform/`, no database or model yet): catalogue validation (Q3, Q4), parsers (Markdown,
  text, HTML main text, PDF text layer with running headers removed), quality gate (Q1, Q2, Q5–Q8), PII redaction
  before chunking (rules; typed placeholders, counts only), injection flag per chunk, structure-aware and fixed
  chunking, OpenLineage-style run events validated against `schemas/lineage-event.json`.
- `scripts/ingest_corpus.py`: all catalogue documents through the pipeline in CI, with quarantine, injection and
  lineage checks; PII recall and gold-span reachability reported.
- Planted-bug proofs (`scripts/mutation_proof.py`, adapted from Stage 14): 19 bugs across 12 guards; the run also
  fails if a planted bug is not restored.

- Postgres 17 + pgvector store (`db/schema.sql`, `src/kplatform/store.py`): documents, chunks with copied access
  fields, BM25 keyword rows, quarantine, tombstones, lineage events; the current-version flip, quarantine and
  "forget" each in one transaction.
- Folder connector with a 60-second watch mode; keyword normaliser shared by both BM25 backends.
- NER name finder (spaCy `en_core_web_sm` 3.8.0, pinned wheel) and 200 generated synthetic records for PII recall.
- `scripts/load_corpus.py`: the whole catalogue into Postgres, checked against the independent oracle.
- `docker-compose.yml` (database), `.env.example`, `requirements-platform.txt`.
- Retrieval core: the access rule as SQL inside both legs and as a separate post-check (`access.py`); BM25 with
  statistics over the permitted chunks, in SQL and in Python; pgvector cosine search (HNSW, iterative scan);
  reciprocal rank fusion; cross-encoder rerank; four modes for the ablations (`search.py`); the in-memory backend
  (`memory.py`); FastEmbed wrappers for bge-small and the MiniLM cross-encoder with a hashed query-vector cache
  (`models.py`); `config/platform.toml`.
- Parity tests: Postgres and the in-memory backend rank every dev query the same; search over Postgres returns no
  chunk the independent oracle calls a leak or stale.
- Planted bugs for each SQL access condition, the stale filter, the post-check, the in-memory filter and both caches.
- API v1 (FastAPI, `src/kplatform/api.py`, contract in `docs/openapi.json`): search, citations, ingest, forget,
  status and lineage. Tenant-bound keys stored as hashes (`config/keys.toml`, values from `KP_KEY_*`), constant-time
  checks, identical 401s, per-key rate limits, admin keys separate from app keys (`keys.py`).
- Traces (`telemetry.py`): an attribute allow-list, the query only as a salted SHA-256, one child span per search
  stage; exported to Jaeger in the compose stack.
- `scripts/verify_forget.py`: plants a canary document, forgets it through the API and checks every table, the
  cache, spans and log lines (three runs in CI).
- `Dockerfile` (non-root), compose stack with the API and Jaeger, and a "Container (API)" CI job.
- Planted bugs for key binding (property, role), admin-only routes, query text on spans and forget clearing the
  cache: 38 in all.
- Dev evaluation (M3): registered metrics (`eval/metrics.py`), bootstrap and exact zero-rate bounds
  (`eval/stats.py`), the naive baseline B0 (`eval/baseline.py`), a passage-vector cache (`eval/vector_cache.py`) and
  `scripts/eval_dev.py` (B0, the platform and four ablations, three runs, report per run); a "Dev evaluation (real
  models)" CI job. `load_corpus.py --chunker fixed` loads the chunking ablation.
- `scripts/ops_metrics.py`: ingest latency (O2) and a wall-clock freshness simulation (O3, 20 changes, 60-second
  poll); an "Operations" CI job. The dev report adds a per-stage time breakdown.
- `scripts/tune_dev.py` and a "Dev tuning sweep" workflow: the platform at several rerank depths on dev, with a
  selection rule fixed before any result. The Search job writes `EXPLAIN ANALYZE` plans of the three slowest
  keyword queries (`PgStore.explain_keyword`, dev queries only).
- Committed results: `results/ops/` (O2, O3) and a second dev report with stage times.
- Committed results: both rerank-depth sweeps (`results/tuning/`). Dev reports and sweeps list the missed queries;
  the sweep adds a no-rerank reference row on the same database.
- Committed results: the dev evaluation at rerank depth 20 (O1 FAIL, 1,274 ms) and a third sweep; the PR #10
  dev evaluation (seed-16 PII run); the PR #11 dev evaluation and fourth sweep with runner CPU and benchmark.
- `scripts/bench_env.py`: every timed job records the runner's CPU and a fixed reranker benchmark (handoff A51).
- O1 job (`scripts/o1_job.py`, workflow `.github/workflows/o1.yml`, manual trigger only; amendments A53 and A53.1,
  owner decisions 7 and 8): `VACUUM ANALYZE` (`PgStore.vacuum_analyze`) and the CPU benchmark check before every timing, the depth sweep
  and the verdict on one runner, INVALID-RUNNER marking with one re-run, worst valid run decides, CPU named with
  every result. Seven planted bugs guard the check.
- Dev regression gate (`scripts/dev_gate.py`, a CI step after the dev evaluation; handoff A52): safety counts 0, no
  answerable query lost against the committed baseline, recall@5 not below the baseline's CI low. Three planted
  bugs guard it (55 in all).
- The O1 job runs only by manual trigger, so pushes do not use up its attempts (at most 6, every one kept in
  `results/o1/`); `tests/test_o1_workflow.py` and two planted bugs hold the trigger. Attempts 1 and 2
  (run 47472542689) were INVALID-RUNNER: AMD EPYC 7763, benchmark p50 194.7 and 198.9 ms against 135.8 ms.
  Attempt 3 (run 47520292589) was valid (Intel Xeon 6975P-C, 104.8 ms): the rule picked depth 15 and O1 passed
  there (worst valid p95 714.5 ms); depth 20 measured 970.3 ms. The configuration stays at 20 pending owner
  decision 9.
- Held-out scorer (`scripts/score_heldout.py`; owner decision 1): refuses a file that is not the sealed set, a
  configuration that differs from `eval/frozen_config.sha256`, and a second scoring; the public summary holds
  aggregates only and names the frozen public commit (`--commit`). Four planted bugs guard it (61 in all).
- `docs/ARCHITECTURE.md` (system and search diagrams, components, scaling path) and `SECURITY.md` (risks with their
  measured proofs, OWASP LLM Top 10 mapping, secrets).
- Held-out result (verification log 34): the 40 sealed queries scored once in the private repository on the frozen
  configuration; every registered mark passed (Q1 0.879, H1 +0.182 with paired CI low +0.061, H2 +0.2, S1–S5 all
  0). Only the aggregate summary is published (`results/heldout/heldout-47583405451/summary.json`).
- Knowledge Platform Explorer (`explorer/`, ADR 0017): a read-only Streamlit app over stored results of real runs
  (dev, O1 attempts 1–3, held-out scores and hashes, operations and privacy), 46 figures, each with a Source button
  quoting its verification-log row, run, date and stored file. `kplatform.explorer` checks every figure against its
  source and the registered marks, and checks that no sealed held-out item is in the app's data; nine planted bugs
  guard it (74 in all). The private store gained `scripts/check_public.py`, which searches every public commit for
  sealed question text (0 found, 2026-12-06).
- `README.md` rewritten around the measured results; `docs/DECISION_MEMO.md` (pilot recommendation, costs, go /
  no-go marks); `docs/VIDEO_SCRIPT.md` (85-second repository walkthrough; the Explorer video follows in Phase 3).

### Changed

- The O1 verdict comes from the O1 job; the dev evaluation still times P and reports it as information (A53). The
  O1 mark (p95 ≤ 800 ms) is unchanged, and every earlier O1 FAIL stays on record.
- Rerank depth 20 → 15 (`config/platform.toml`), picked by the A47 rule in the O1 verdict run (owner decision 9,
  handoff A54). O1 PASS at depth 15 (worst p95 714.5 ms on a valid runner); this costs one retrieval miss (d29, a
  property query); depth 20 measured 970.3 ms. The dev gate waives exactly d29, citing decision 9; its baseline
  and 0.846 recall floor are unchanged. Four planted bugs guard the waiver (65 in all).
- Rerank depth 30 → 20 (`config/platform.toml`), chosen on dev by the pre-declared rule (handoff A49).

- The NER name model runs on tenant documents only; model-found names pass the same ordinary-word filter as the
  rules (30,522 false names in the Food Code before the fix).

- Public HTML pages are stored as their `<main>` text (`.txt`); the raw pages carried a token that secret scanners
  flag. No pinned hash changed.

### Fixed

- Résumé bullets: shorter versions with log rows in brackets (PR #22); runner variance stated as about 1.9×, the
  logged 1.86× to 1.90× (PR #23).
- README: "Try it live" link to the deployed Explorer and the case study; the link check reads Community Cloud's
  status API for the Explorer, which answers an anonymous checker at the root with a sign-in redirect (log 38).
- The Explorer cached the verification log for the life of the server process, so after a redeploy that added a
  log row (Streamlit Cloud updates a running app in place) a new figure failed with "verification log has no row".
  Found on the local server after the row-35 change. Files are now cached only while their change time and size are
  unchanged; a test and a planted bug guard it (75 in all).
- Runbooks named features that are not built: the leak runbook's per-tenant serving switch and the deletion
  runbook's per-document check are now marked Roadmap, with what to do until then; the Explorer is Phase 3.
- The folder watcher now embeds new chunks and clears the search caches after every poll (`Platform.sync`,
  `Platform.watch`); before, a document dropped in the folder was keyword-searchable only until something else
  embedded it. Two planted bugs guard the fix (40 in all).
- A search asking for more results than the rerank depth now gets the reranked head and then the rest in fused
  order; before, it got only the reranked chunks (found in the depth sweep: depth 5 returned 5 of 10).
- The keyword query is planned for each call (`prepare=False`); psycopg's automatic preparation after five runs can
  leave Postgres on one generic plan for every principal. A Postgres test and a planted bug guard each fix
  (42 planted bugs in all). The Search job times the keyword call both ways.
- PII: names between a contact verb and their own phone number or address, and names that open a sentence before
  "said", are now redacted (tuned on generated seed 17 only; handoff A50). Three planted bugs guard the rules
  (45 in all).
