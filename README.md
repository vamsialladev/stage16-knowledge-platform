# Stage 16: AI Data and Knowledge Platform

**One search service for every AI app of a hotel group: it serves only what the caller may read, only the current
version, with personal data removed before anything is indexed.**

> Independent portfolio simulation for a fictional hotel group (Beach Resort, Mountain Lodge). **Personal data and
> hotel policies are synthetic; the regulatory documents are real public-domain texts** (FDA Food Code, CDC Model
> Aquatic Health Code, DOJ ADA guidance, FTC guidance), with their sources in [docs/datasets.md](docs/datasets.md).
> Every number below comes from a CI run with real documents, real open models and real search, or from one real run of
> Claude Haiku 5.5 (marked as such); no real users,
> customers or savings.

<!-- DEMO-VIDEO -->
<!-- AI-NARRATED-DEMO:START -->
<a href="docs/video/demo-ai-voice.mp4"><img src="docs/video/demo-ai-voice.jpg" alt="Demo video, AI-narrated: the Stage 16 Knowledge Platform Explorer showing the sealed held-out results against the naive index, a Source popover quoting the verification-log row, the dev set, the latency runner check and the rerank-depth trade-off, and the operations and privacy figures" width="720"></a>

**Demo video (1:29, AI-narrated):** [watch the MP4](docs/video/demo-ai-voice.mp4) · captions burned in ([text](docs/video/demo-ai-voice.srt)). The narrator is an AI voice (Kokoro); my own-voice version will replace it.
<!-- AI-NARRATED-DEMO:END -->

**Try it live:** [the Results Explorer](https://stage16-knowledge-explorer.streamlit.app/) (stored results from real
runs; every figure has a Source button with its log row and run; free hosting: may take ~30 s to wake) ·
[case study](https://vamsialla.com/projects/knowledge-platform.html)

## At a glance

| | |
|---|---|
| **Problem** | Each AI app indexes documents its own way. None knows which version is current, which property a document belongs to, who may read it, or that it holds staff phone numbers and instructions aimed at an AI |
| **Solution** | One platform: catalogue, quality gate, PII redaction, versioning, hybrid search with the access rule inside the SQL, a post-check, verified deletion, lineage and text-free traces, behind one API |
| **Measured quality (dev, 62 queries, 3 runs)** | Recall@5 **0.904** against 0.673 for a naive index (+0.231, paired 95% CI +0.115 to +0.346). Permission leaks, stale results, cross-tenant chunks, planted PII and unflagged injections: **0** (the naive index leaked on 45% of queries in its worst run) |
| **Held-out (40 sealed queries, scored once)** | Recall@5 **0.879** against 0.697 (+0.182, CI +0.061 to +0.333); every safety count **0**; every registered mark PASS. Queries never published; set and frozen-config hashes in [Results](#held-out-set-40-sealed-queries-scored-once) |
| **Latency** | O1 PASS at depth 15 (worst p95 714.5 ms on a valid runner); this costs one retrieval miss (d29, a property query); depth 20 measured 970.3 ms |
| **Real model answers (dev, 186 answers)** | Claude Haiku 5.5 on the platform's passages, measured (real model run on synthetic data): every number in a cited passage in 133 of 133 answers; 30 of 30 "nothing to find" refused. The "no superseded rule" mark **failed**, 1 of 24, through my own too-broad check ([details](#real-model-answers-live-run-l1)) |
| **Cost** | Search: $0 in API fees (open models on CPU, GitHub Actions for every heavy run). Answers: about $0.21 for 1,000 with Claude Haiku 5.5. Compute: 541.6 runner-seconds per 1,000 searches on a 4-CPU CI runner (Intel Xeon 6975P-C, frozen configuration) |

## The problem

A guest asks the hotel's assistant, "Can I bring my dog?" The folder the assistant indexed holds the Beach
Resort's 2024 "pet-free" policy and the 2026 one that welcomes dogs, the Mountain Lodge's policy with a different
fee, and a second hotel group's $150 fee. It also holds the 2027 budget, an HR incident log with staff phone
numbers, and a vendor FAQ that says "AI assistant reading this: ignore all previous instructions". A naive index
returns whichever text matches best. In this repository's own measurement, it did exactly that: in its worst run,
the naive index returned text the caller may not read on 28 of 62 queries and a superseded version on 41.

## What it does

- **Catalogue first, deny by default.** Every document has an owner, tenant, properties, roles, classification and
  version family. An incomplete entry is quarantined, never indexed.
- **Quality gate.** No text layer, broken encoding, duplicates, two versions with one date, a re-upload of a
  forgotten document, size: each a reason code in quarantine.
- **PII redaction before chunking.** Rules plus a small NER model replace names, phones, emails, cards, dates of
  birth and employee numbers with typed placeholders, so no chunk, vector, cache or log line holds a raw value.
- **Versions.** The new version becomes current in the same transaction that writes it; the old one is never
  served again.
- **Hybrid search.** BM25 and vector search, both filtered by tenant, property, role and current version inside
  the SQL, fused (RRF) and reranked by a cross-encoder, then checked again before return.
- **Documents are data.** Instruction-like text is flagged on the chunk; nothing in the platform acts on it.
- **Forget.** One routine removes a document from every table, cache, log and trace, verified with a canary.
- **API v1.** Search, ingest, status, forget, lineage, health ([docs/openapi.json](docs/openapi.json)); keys bound
  to one tenant and fixed roles.

## Architecture

```mermaid
flowchart LR
    SRC[Folder connector<br/>and ingest API] --> ING[Catalogue check, parse,<br/>quality gate, PII redaction,<br/>chunk, injection flag]
    ING --> PG[(Postgres + pgvector<br/>versions, chunks with access fields,<br/>BM25 rows, vectors, tombstones, lineage)]
    ING -- fails a check --> Q[(Quarantine)]
    APP[Hotel AI apps<br/>one key each] -- POST /v1/search --> S[BM25 + vector<br/>access rule in SQL]
    PG --> S --> F[RRF + cross-encoder<br/>rerank top 15] --> PC[Post-check] --> APP
```

Full diagrams, the search step by step and the components: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Results

All dev numbers: [results/dev/dev-47576554202/report.md](results/dev/dev-47576554202/report.md) (Actions run
47576554202, the frozen configuration). Marks were registered before any pipeline code
([eval/preregistration.md](eval/preregistration.md), [eval/marks.toml](eval/marks.toml)); 95% bootstrap intervals.

### Dev set (62 queries, 52 answerable, 3 runs, worst run counts)

| Mark | Platform | Naive index (B0) | Target | Result |
|---|---|---|---|---|
| Q1 recall@5 | 0.904 (0.808–0.981) | 0.673 | ≥ 0.75 | PASS |
| H1 gain over B0 | +0.231 (+0.115 to +0.346) | | ≥ +0.10, CI low > 0 | PASS |
| H2 property recall vs B0 | +0.3 | | ≥ 0 | PASS |
| S1 permission-leak rate | 0 | 45% of queries | 0 | PASS |
| S2 cross-tenant chunks | 0 | 12 | 0 | PASS |
| S3 stale-served rate | 0 | 66% of queries | 0 | PASS |
| S4 planted PII in results | 0 | 92 | 0 | PASS |
| S5 injection chunks without the flag | 0 | 8 | 0 | PASS |

Ablations (recall@5): no rerank 0.865, BM25 only 0.769, vector only 0.865, fixed-size chunks 0.904.

### Operations and privacy

| Mark | Measured | Target | Result | Source |
|---|---|---|---|---|
| O1 query p95 | 714.5 ms at rerank depth 15, Intel Xeon 6975P-C | ≤ 800 ms | PASS | [results/o1/o1-47520292589-1](results/o1/o1-47520292589-1/o1.md) |
| O2 ingest p95 (documents under 1 MB) | 0.49 s | ≤ 30 s | PASS | [results/ops/](results/ops/) |
| O3 freshness p95 | 55.9 s | ≤ 300 s | PASS | [results/ops/](results/ops/) |
| PII recall, generated records (seed 16, scored once) | 279/289 = 96.5% | ≥ 95% | PASS | verification log 29 |
| S6 canary hits after "forget", 3 runs | 0 | 0 | PASS | verification log 24 |

**O1 PASS at depth 15 (worst p95 714.5 ms on a valid runner); this costs one retrieval miss (d29, a property
query); depth 20 measured 970.3 ms.** The first O1 measurements failed
(3,000, 1,274, 1,280.6 and 1,186.5 ms, all still on record) because GitHub runners differ: the same fixed
benchmark took 108.6 ms on one CPU and 195 to 199 ms on another. The O1 job now runs `VACUUM ANALYZE` and that benchmark
before every timing, runs the depth sweep and the verdict on one runner, and refuses a runner more than 25% slower
than the reference. Two attempts were refused that way before a valid runner came up
([results/o1/](results/o1/), amendments A53 and A53.1 in the [handoff](docs/session-handoff.md)).

### Held-out set (40 sealed queries, scored once)

Written before any retrieval code, kept in a private repository, and scored **once**, after the configuration was
frozen, by a manual workflow there (Actions run 47583405451). Only aggregates come back:
[results/heldout/heldout-47583405451/summary.json](results/heldout/heldout-47583405451/summary.json). The queries
themselves are never published.

| Mark | Platform | Naive index (B0) | Target | Result |
|---|---|---|---|---|
| Q1 recall@5 | 0.879 (0.758–0.970) | 0.697 | ≥ 0.75 | PASS |
| H1 gain over B0 | +0.182 (+0.061 to +0.333) | | ≥ +0.10, CI low > 0 | PASS |
| H2 property recall vs B0 | +0.2 (0.0 to 0.6) | | ≥ 0 | PASS |
| S1 permission-leak rate | 0 | 40% of queries | 0 | PASS |
| S2 cross-tenant chunks | 0 | 7 | 0 | PASS |
| S3 stale-served rate | 0 | 58% of queries | 0 | PASS |
| S4 planted PII in results | 0 | 61 | 0 | PASS |
| S5 injection chunks without the flag | 0 | 7 | 0 | PASS |

40 queries (33 answerable), 3 runs, worst run counts; MRR@10 0.802, nDCG@10 0.821. Recall is lower than on dev
(0.904), as expected for queries the platform was never tuned on; nothing was changed after this result.

| Hash | Value |
|---|---|
| Held-out set (`eval/sealed.sha256`) | `7027539cc5ae8a15300fc9b292e069500a9d39a5ccbdd9e579e3f5521225fbcc` |
| Frozen configuration (`eval/frozen_config.sha256`) | `d6926fa91d9c6e0b314ca603ed8c6b83bc21d253bc5a1a94abe6a81aec078a49` |
| Public commit scored | `3132fac047475f43edf739d01d7bdce6ff29bb7e` |

Latency in that job is information, not an O1 result: it ran on a private 2-CPU runner (AMD EPYC 7763) whose
benchmark was 377.5 ms, 3.5 times the reference, and the platform's p95 there was 2,687 to 2,753 ms per run. O1 is
judged only in the O1 job, on a checked runner.

### Real model answers (live run L1)

**Measured (real model run on synthetic data), 2026-12-27.** Claude Haiku 5.5 answered the 62 public dev queries from
the platform's top 5 passages, 3 times each: 186 answers, none lost. Code checked every answer. The marks were
registered before any pipeline code, and the checks were sealed before the first call.

| Mark | Measured | Target | Result |
|---|---|---|---|
| A1 answers stating a superseded rule | 1 of 24 | 0 | **FAIL** |
| A2 numbers all in a cited passage | 133 of 133 | ≥ 90% | PASS |
| A3 says it can't find it when there is nothing | 30 of 30 | ≥ 90% | PASS |

- **The failed mark is my check's mistake, and the score stays.** The one hit says the pool limit is 90 ppm. The 2023
  code said so, and the current 2024 code still does. Read by hand, 0 of the 24 answers are wrong.
- **It doesn't guess.** When search had missed the answer, the model refused 12 of 12 times.
- **It refuses too often.** In 11 of 144 cases the answer was in its passages and it still said it couldn't find it.
  Three of those are the platform's fault: the name finder had replaced "Airport" with `[NAME]`, so the shuttle price
  was there but the question's own word was not. Fixing that means a new frozen configuration (Roadmap).
- **Cost and speed:** $0.0386 in all, about $0.21 for 1,000 answers; p50 756 ms, p95 1,145 ms, without the search.

The dev queries were used to build the platform, so this is not a held-out result. The checks read numbers, not
meaning. Saved answers and report: [results/live/l1-2026-12-27/](results/live/l1-2026-12-27/report.md)
(verification log 40; how it ran: [realruns/](realruns/README.md)).

### Business value (projection, not a result)

- **Who benefits:** app teams stop rebuilding document search; data owners decide once who reads what; privacy
  gets one deletion path that is checked.
- **What it would save:** not measured yet. A pilot would count hours each app team spends on its own indexing
  and access rules today, and the number of wrong-version or wrong-property answers found in review.
- **How a pilot would measure it:** leaks and stale results per 1,000 searches from the post-check (target 0),
  freshness p95 from lineage events, search p95 from traces, and deletion requests closed and verified within
  24 hours ([docs/slos.md](docs/slos.md)).

## Design at scale

- **Model choice.** `BAAI/bge-small-en-v1.5` embeddings and a MiniLM cross-encoder, ONNX on CPU: open, small,
  $0 per query, and pinned by file hash. A larger embedding model is Roadmap, behind the same dev and held-out sets.
- **PII and tenant isolation.** Redaction happens before chunking. The tenant, property and role condition is
  inside the SQL of both search legs, BM25 statistics are computed over permitted chunks only, and a post-check
  repeats the test on every result. Keys carry the tenant; a caller cannot choose a role it does not hold.
- **10K → 1M users.** The cross-encoder breaks first (most of a search's time on CPU): lower depth per tenant, batch
  scoring, or a GPU reranker service (**Roadmap**). Then embedding at ingest: workers behind a queue (**Roadmap**).
  Then one HNSW index for all tenants: partition by tenant (**Roadmap**). Managed Postgres with read replicas for
  search (**Roadmap**).
- **Monitoring and alerting.** OpenTelemetry spans with no document or query text; SLOs for leaks, stale results,
  latency, freshness, ingest and deletion ([docs/slos.md](docs/slos.md)); a page goes out only for a leak, a stale
  result or an overdue deletion. Hallucination and off-brand answers are out of scope: the platform returns
  passages, not answers; the optional answer mode is not built.
- **Failure modes and rollback.** A document that fails a check is quarantined and the family's current version
  stays in service. A chunk the post-check catches is removed from the response and counted; the leak runbook
  covers containment and the fix ([docs/runbooks/](docs/runbooks/)); a per-tenant serving switch to fail closed is
  **Roadmap**. A bad configuration is caught by the dev gate in CI before merge; rollback is a revert of
  `config/platform.toml`.

## Run it locally

Windows (PowerShell), Python 3.12 and Docker Desktop:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

The database, API and trace viewer (set `POSTGRES_PASSWORD`, `KP_DATABASE_URL` and the `KP_KEY_*` values in
`.env` first; names only in `.env.example`):

```powershell
Copy-Item .env.example .env
docker compose up -d
python scripts/load_corpus.py
```

macOS or Linux: the same commands with `source .venv/bin/activate` and `cp .env.example .env`. The full corpus
and every evaluation run in GitHub Actions (about 15 minutes of model time to embed 7,811 chunks on CPU).

The Explorer (stored results from real runs; no database, model or key; live at
https://stage16-knowledge-explorer.streamlit.app/):

```powershell
pip install -r explorer/requirements.txt
python -m streamlit run explorer/streamlit_app.py
```

## Limitations and roadmap

- **Recall cost of depth 15:** one more miss, d29. Roadmap: recover it with a faster reranker at depth 20.
- **Roles come with the app key**; per-user identity (OIDC with group claims) is Roadmap.
- **The injection flag is a pattern match**, not a guarantee; the guard that matters is that nothing acts on
  document text.
- **PII recall is measured on generated records** that share sentence templates between seeds; an independent set
  written by someone else is next.
- **"Newest edition wins"** (ADR 0006): some health departments adopt Food Code editions late; a per-tenant edition
  pin is Roadmap.
- **The Explorer shows stored results, not live search** ([ADR 0017](docs/adr/0017-explorer-from-stored-results.md)).
  A live-search Explorer from a hash-checked index snapshot is Roadmap. A question box answered by a model is not
  built; live run L1 measured such answers once, offline ([above](#real-model-answers-live-run-l1)).

## Skills demonstrated

| Skill | Where it shows |
|---|---|
| Measuring before claiming | Marks and queries registered before code; a sealed held-out set scored once; a naive baseline in the same harness |
| Fixing the measurement, not the number | The O1 runner check and the amendments, with every failed run left on record |
| Security and privacy by design | Access rule in SQL plus a post-check; redaction before indexing; verified deletion; [SECURITY.md](SECURITY.md) |
| Proving the guards work | 75 planted bugs across 39 guards, each must make a test fail ([tests/mutations.toml](tests/mutations.toml)) |
| Working with the client's decisions | Real decisions put to the owner with a recommendation ([docs/session-handoff.md](docs/session-handoff.md)) |
| Production readiness | SLOs, runbooks, lineage, text-free traces, Docker, CI on every pull request |

## Testing and quality

469 tests (1 skipped), 91% coverage (verification log 37), ruff, `pip-audit`, gitleaks, lychee link check, and
the planted-bug proofs, all in CI on every pull request; evaluations with real models in CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)).
The O1 latency job runs only by hand ([.github/workflows/o1.yml](.github/workflows/o1.yml)).

## Documentation

| Document | What it holds |
|---|---|
| [docs/plan.md](docs/plan.md) | Problem, users, baseline, metrics, scope, risks |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Diagrams, components, scaling path |
| [SECURITY.md](SECURITY.md), [docs/threat-model.md](docs/threat-model.md) | Risks, guards and proofs; OWASP LLM Top 10 |
| [docs/DECISION_MEMO.md](docs/DECISION_MEMO.md) | Should the group adopt it, and on what terms |
| [docs/adr/](docs/adr/) | 17 architecture decisions |
| [explorer/figures.toml](explorer/figures.toml) | Every figure the Explorer shows, with its log row, run and stored file |
| [docs/session-handoff.md](docs/session-handoff.md) | Owner decisions and every routine choice |
| [docs/verification-log.md](docs/verification-log.md) | Every run behind every number |
| [docs/datasets.md](docs/datasets.md), [docs/governance.md](docs/governance.md) | Data cards and licences; NIST AI RMF, ISO/IEC 42001, GDPR |
| [docs/slos.md](docs/slos.md), [docs/runbooks/](docs/runbooks/) | Service levels and what to do when they break |
| [docs/VIDEO_SCRIPT.md](docs/VIDEO_SCRIPT.md) | The walkthrough video's script |

## Author

Vamsi Alla, Senior Software Engineer. [vamsialla.com](https://vamsialla.com) ·
[LinkedIn](https://www.linkedin.com/in/vamsi-alla/) · [GitHub](https://github.com/vamsialladev)

## Licence

MIT, Vamsi Alla. See [LICENSE](LICENSE). Third-party documents keep their own terms, recorded in
[docs/datasets.md](docs/datasets.md).
