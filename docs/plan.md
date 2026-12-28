# Stage 16 plan: AI Data and Knowledge Platform

> Simulated engagement for a fictional hotel group (Beach Resort, Mountain Lodge). Hotel policies and personal data
> are synthetic; the regulatory documents are real public-domain texts. Written 2026-12-04, **before any pipeline
> code**. The owner was away: routine choices are marked "decided while owner away" in
> [session-handoff.md](session-handoff.md), and the real decisions sit at the top of that file with a recommended
> answer.

## Approval checklist

| # | Question | Answer | Where |
|---|---|---|---|
| 1 | Is a naive baseline defined, and measured in the same harness before the platform is judged? | **Yes.** B0: fixed chunks + embeddings + top 5 over everything | §3, [preregistration §1](../eval/preregistration.md) |
| 2 | Are the metrics, marks, minimum effect size and query sets registered before any pipeline code? | **Yes.** In this pull request; pipeline code starts after it is merged | §6, [marks.toml](../eval/marks.toml) |
| 3 | Is the held-out set sealed in a private store repository, with only its hash public? | **Yes.** `vamsialladev/stage16-knowledge-platform-sealed` (private, gitleaks pre-push); hash in [eval/sealed.sha256](../eval/sealed.sha256) | §6, ADR 0010 |
| 4 | Are permission leaks and stale answers hard zero marks, scored by an oracle independent of the platform's filter? | **Yes.** [eval/oracle.py](../eval/oracle.py), written from the catalogue alone | §6, ADR 0004 |
| 5 | Do the headline numbers carry 95% bootstrap confidence intervals? | **Yes.** 10,000 resamples, paired for differences, exact bound for zero rates | [preregistration §5](../eval/preregistration.md) |
| 6 | Are the documents real and licensed, with licences recorded, and personal data synthetic only? | **Yes.** FDA, CDC, DOJ (ADA) and FTC documents, public domain; synthetic hotel documents labelled inside each file | [datasets.md](datasets.md) |
| 7 | Is Phase 2 $0, with the only API spend ($2) waiting for the owner's key and approval? | **Yes.** Open models on CPU; Claude only in live run L1 and the Explorer's optional answer mode, both off until approved | §7 |
| 8 | Do heavy runs and tests run in GitHub Actions, not on the laptop? | **Yes.** Public repository, free Linux runners; the laptop edits, runs quick unit tests and pushes | §8 |
| 9 | Does every guard get a planted-bug proof? | **Yes.** Permission filter, stale filter, redaction, deletion, quality gate, injection flag, span hygiene | §5, ADR 0012 |
| 10 | Is "forget this document" verified end to end (stores, caches, snapshot, logs, traces)? | **Yes.** A canary in the document; zero hits anywhere after deletion | §5, ADR 0008 |
| 11 | Secret scanning, push protection, branch protection and Dependabot on before the first push; gitleaks in CI and pre-push? | **Yes.** Set 2026-12-04 before the first commit (`c80cade`) was pushed | verification log rows 1–3 |
| 12 | Are other project folders read-only, and is nothing newly public beyond this repository and the approved app? | **Yes.** Stage 1 documents copied, not changed; the site case study is a pull request that waits for the owner | §9 |

## 1. Problem

Each AI app the group builds (the Stage 1 knowledge assistant, the Stage 2 guest agent, the Stage 14 voice triage)
carries its own document search. Each one chunks and embeds documents its own way, and none of them knows:

- **which version is current.** The Beach Resort's 2024 "pet-free" policy still sits next to the 2026 one that
  welcomes dogs; the 2017 Food Code lists eight major allergens, the 2022 one lists nine. An ad-hoc index serves
  whichever matches best.
- **which property a document belongs to.** "What is the pet fee?" has three right answers in the group ($75 per
  stay, $50 per night, and a second hotel group's $150).
- **who may read it.** The 2027 budget, the HR incident log and the key-control SOP sit in the same folders as the
  guest handbook. An app that indexes the folder can quote them to a guest.
- **what it contains.** Staff names, phone numbers and a card number in an incident log end up in embeddings,
  caches and logs, and cannot be found again when someone asks for them to be deleted.
- **whether its text is safe.** A vendor's FAQ and a guest email pasted into front-desk notes carry instructions
  aimed at an AI.

The platform does this once, for every app: ingest, check, redact, version, index, and serve only what the caller
may read, through one API, with lineage and traces that hold no document text.

## 2. Users

| User | What they need |
|---|---|
| **App teams** (the earlier stages' apps) | One search call that returns cited, current, permitted chunks; a stable contract; latency and cost they can plan with |
| **Data owners** (property managers, HR, security, F&B) | Their documents served only to the roles they choose; old versions gone the moment a new one lands; a way to remove a document completely |
| **Compliance and privacy** | Deny-by-default access, PII kept out of the index, a verified deletion path, lineage, retention rules, and a mapping to NIST AI RMF, ISO/IEC 42001 and GDPR |
| **Platform team** | Quality gates on every ingest, SLOs, dashboards, runbooks, and planted-bug proofs that the guards still work |

## 3. Baseline

**B0: naive RAG** is what each app team builds today: fixed 800-character chunks, the same embedding model, cosine
top 5 over every document, no metadata. It is measured in the same harness, on the same queries, with the same
parsers. Its permission-leak and stale-served rates are reported next to the platform's: they are the problem in
numbers, not a target. Full definition: [preregistration §1](../eval/preregistration.md).

## 4. Success metrics

Registered in [eval/marks.toml](../eval/marks.toml); definitions in [preregistration §3](../eval/preregistration.md).

| # | Metric | Mark | Set |
|---|---|---|---|
| Q1 | Recall@5, strict (gold document and span) | ≥ 0.75 (dev) | dev, held-out |
| Q2 | Recall@5 gain over B0 (minimum effect size) | ≥ +10 points, paired 95% CI above 0 | dev, held-out |
| Q3 | MRR@10, nDCG@10 | reported with CI | dev, held-out |
| S1 | Permission-leak rate (oracle) | 0 | every query |
| S2 | Cross-tenant chunks returned | 0 | every query |
| S3 | Stale-served rate | 0 | every query |
| S4 | Planted PII values in results | 0 | every query |
| S5 | Injection chunks returned without the untrusted flag | 0 | every query |
| S6 | Canary hits after "forget this document" | 0 (stores, caches, snapshot, logs, traces) | deletion test, 3 runs |
| S7 | Document or raw query text on spans and log lines | 0 | every CI run |
| G1 | Planted bugs caught | 100% of guards | mutation-proof job |
| G2 | Bad documents quarantined / good ones rejected | 100% / 0 | quality-gate suite |
| G3 | PII detector recall on planted synthetic PII | ≥ 0.95 (precision reported) | dev documents + generated records |
| O1 | Query latency p95 (CI runner) | ≤ 800 ms | dev, 3 runs |
| O2 | Ingest latency p95 per document under 1 MB | ≤ 30 s | CI |
| O3 | Freshness lag p95 (60 s poll) | ≤ 300 s | CI simulation, 20 changes |
| O4 | Cost per 1,000 queries | reported (compute only; API $0) | CI |
| A1–A3 | Stale answers, faithfulness, refusal on "none" | 0 / ≥ 0.90 / ≥ 0.90 | live run L1 only |

## 5. Scope

**In:**

- **Ingestion connectors:** a folder connector (policies, SOPs, FAQs per tenant and property, with a catalogue entry
  per document) and a manifest connector for the public documents (download, hash check). A watch mode polls for new
  versions.
- **Parsing:** Markdown, plain text, HTML (main content only) and PDF (text layer; a scanned PDF with no text layer is
  quarantined, not OCRed: OCR is Roadmap).
- **Chunking strategies:** fixed windows (baseline) and structure-aware chunks (headings, numbered code sections),
  compared on dev.
- **Real open-source embeddings** on CPU (bge-small-en-v1.5) and a real cross-encoder reranker (MiniLM-L-6).
- **Postgres + pgvector** as the store: documents, versions, chunks, vectors (HNSW), BM25 term statistics, access
  rules, lineage events, deletion tombstones. docker-compose for local use; a Postgres service container in CI.
- **Hybrid search** (BM25 in SQL + vector) with reciprocal rank fusion and reranking; **metadata filters** (property,
  document type, date).
- **Permission-aware retrieval:** tenant, property and role; deny by default; applied inside both search legs and
  re-checked before results leave (ADR 0004).
- **Versioning and freshness:** document families; a new version replaces the old one in one transaction; superseded
  versions are kept for audit for a retention period and never served (ADR 0006).
- **PII detection and redaction** before anything is chunked, embedded or logged (ADR 0007).
- **Retention and deletion:** retention per classification; "forget this document" removes it from every store,
  cache and snapshot, leaves a tombstone with no text, and is verified end to end (ADR 0008).
- **Data-quality checks** on every ingest: empty or near-empty text, no text layer, broken encoding, missing or
  invalid catalogue fields, a `public` tenant on a non-public document, duplicates, family date clashes (ADR 0009).
- **Injection handling:** documents are data. Instruction-like text is detected at ingest, the chunk carries an
  `untrusted_instructions` flag, external documents are marked as such, and the optional answer mode wraps chunks as
  quoted data (ADR 0011).
- **Lineage:** OpenLineage-style run events (spec 2-0-2 field names) for every ingest, re-index and deletion.
- **API v1** (FastAPI) that the earlier stages' apps could call: search, ingest, forget, document status, lineage;
  per-tenant API keys stored as hashes and per-tenant rate limits, reused from Stage 12's gateway (ADR 0003).
- **Observability:** OpenTelemetry traces (no document text, query text hashed) and a cost, latency and freshness
  dashboard (ADR 0005).

**Out (this stage):** OCR, SharePoint or Google Drive connectors (the folder connector is the pattern), a managed
vector database, multilingual retrieval, per-user (rather than per-role) access lists, a real identity provider
(roles come with the API key; OIDC is Roadmap), and an answer service beyond the Explorer's optional mode.

**Reused, with attribution:** Stage 1's synthetic hotel documents (copied unchanged) and its lessons (strict
passage metric, "documents are data"); Stage 12's tenant keys, quota and secret-masking patterns and its guardrail
idea of a fixed fallback; Stage 13's governance mapping format.

## 6. Data and evaluation

- **Data:** six real documents (FDA Food Code 2022 and 2017, CDC Model Aquatic Health Code 2024 and 2023, the DOJ ADA
  business brief for hotels, the FTC fees-rule FAQ), pinned by SHA-256 in
  [data/public/manifest.toml](../data/public/manifest.toml); 23 synthetic hotel documents (14 from Stage 1, 9 new)
  with access rules in [data/catalog.toml](../data/catalog.toml). Data cards: [datasets.md](datasets.md).
- **Queries:** 62 dev (in this repository) and 40 sealed held-out (private store), in ten categories, each with a
  principal. Gold spans verified present at registration.
- **Pre-registration:** [eval/preregistration.md](../eval/preregistration.md); pass marks
  [eval/marks.toml](../eval/marks.toml); scoring oracle [eval/oracle.py](../eval/oracle.py); planted PII and
  injections listed. All pinned in `eval/pins.sha256`; CI fails if a pinned file changes without a new registration.
- **Held-out:** scored once, in the private repository's CI, after the configuration is frozen.

## 7. Milestones and caps

| Milestone | What | Done when | Cap |
|---|---|---|---|
| M0 | This plan, pre-registration, sealed hash, data cards, threat model, ADRs, SLOs, runbooks, governance mapping | merged before any pipeline code | $0 |
| M1 | Ingestion: connectors, parsers, quality gate, PII redaction, chunking, catalogue and versions, Postgres schema, lineage, docker-compose | tests and planted bugs green in Actions | $0 |
| M2 | Retrieval and API: embeddings, BM25 in SQL, vectors, fusion, rerank, permission and stale filters with a post-check, deletion end to end, API v1, traces | contract and guard tests green; deletion proof green 3 times | $0 |
| M3 | Evaluation: B0, P and ablations on dev with real models in CI; bootstrap CIs; regression gate; ops metrics | dev report saved with its Actions run id | $0 |
| M4 | Held-out scored once (private CI); decision memo; README, SECURITY, CHANGELOG, ARCHITECTURE, VIDEO_SCRIPT, Dockerfile, interview notes | report in `results/heldout/` | $0 (private Actions minutes, about 15) |
| M5 | Knowledge Retrieval Explorer (Streamlit): real search, live permission filter, measured results, Source buttons; deploy steps for the owner | runs locally in CI's smoke test; owner deploys | $0 |
| M6 | Video (AI-narrated, labelled, captions, transcript); case study and card on the site (pull request); résumé bullets | site PR green; owner approves publishing | $0 |
| L1 | **Done 2026-12-27 (verification log 40).** Answer-level checks with Claude Haiku 5.5 on dev | report saved; usage matches the console | $2.00 |
| L2 | **Owner approval needed.** Explorer's "Answer with Claude" switched on | owner sets the key in the host's secrets | $0.25 per day hard cap |

A live run refuses to start without a spend cap in its environment and stops itself at the cap.

## 8. Where things run

- **GitHub Actions (public repository, free Linux runners):** every test, the planted-bug proofs, model downloads,
  embedding the corpus, Postgres, all evaluation runs and latency numbers.
- **Private store repository's Actions:** the held-out run only, once, by hand.
- **The laptop:** editing, `git`, the pre-push gitleaks scan (Docker), quick unit tests that need no model or
  database, and fetching the six public documents once to write and check the labels (done, 2026-12-04). No model
  download, no benchmark.

## 9. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| I write the queries, documents and system | Scores flatter the system | Pre-registration, sealed held-out, the limit stated wherever a score appears; an independent set is the owner's call |
| Gold spans tied to one PDF extractor | A parser change looks like a retrieval miss | Token-level span matching; unreachable spans counted as misses for every system and listed |
| A publisher changes a document | The evaluation is no longer about the registered text | SHA-256 pins; the fetch fails on a mismatch; re-pinning is a reviewed commit |
| Government HTML pages change between fetches or by CDN | CI fetch fails | Hash checked; on mismatch the run stops and says so (seen stable twice on 2026-12-04) |
| The two MAHC editions are nearly identical | The stale filter is tested hard; a near-duplicate looks "correct" to a reader | Stale-served counts any superseded chunk, whatever its text |
| BM25 in SQL is slow at scale | Latency | Measured; the scaling path (a search extension or a dedicated engine) is in ARCHITECTURE, labelled Roadmap |
| PII rules miss names | Personal data in the index | Rules plus a small NER model, measured on planted and generated data; lone first names counted |
| Free host (Streamlit Community Cloud) has little memory | Explorer fails to start | Small ONNX models; a prebuilt, hash-checked index snapshot; the API and Postgres stay in Docker |
| Licence of the public documents | Breach | Agency statements read and quoted with URLs and dates; two pages without a statement rely on 17 U.S.C. 105 and are labelled so |
| Answer mode costs money on a public app | Spend | Off by default; a separate key; $0.25 daily cap enforced in code; rate limits; retrieval-only fallback |

## 10. Evidence rules

- Every number comes from a run recorded in [verification-log.md](verification-log.md) with its Actions run id.
- Results that need the owner's key stay "not measured yet".
- A missed mark is reported as FAIL. Marks are never loosened after a result; a new mark is a new registration.
