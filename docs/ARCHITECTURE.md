# Architecture

> Stage 16 of a simulated client engagement for a fictional hotel group (Beach Resort, Mountain Lodge). Personal
> data and hotel policies are synthetic; the regulatory documents are real public-domain texts. Anything not built
> is marked **Roadmap**.

The platform sits between the group's documents and every AI app that searches them. It decides **before any text
is read** what a caller may see, serves only the current version of each document, and keeps personal data out of
chunks, vectors, caches and logs.

## System

```mermaid
flowchart LR
    subgraph Sources
        F[Folder connector<br/>60 s poll]
        A[POST /v1/documents<br/>admin key]
        C[(Catalogue<br/>data/catalog.toml)]
    end
    subgraph Ingest["Ingest pipeline (src/kplatform/pipeline.py)"]
        V[Catalogue check<br/>Q3, Q4]
        P[Parse<br/>MD, text, HTML main, PDF text]
        Q[Quality gate<br/>Q1, Q2, Q5 to Q8]
        R[PII redaction<br/>rules + small NER]
        K[Chunk<br/>structure-aware]
        I[Injection flag]
    end
    subgraph Store["Postgres 17 + pgvector (one store)"]
        D[(documents, versions,<br/>current flag)]
        CH[(chunks with copied<br/>access fields)]
        KW[(BM25 keyword rows)]
        VE[(vectors, HNSW)]
        QU[(quarantine)]
        TB[(tombstones)]
        LI[(lineage events)]
    end
    subgraph Serve["Search (src/kplatform/search.py)"]
        S1[BM25 top 50<br/>access rule in SQL]
        S2[Vector top 50<br/>access rule in SQL]
        RR[Reciprocal rank fusion<br/>k = 60]
        CE[Cross-encoder rerank<br/>MiniLM, CPU]
        PC[Post-check<br/>access + current]
    end
    APP[Hotel AI apps<br/>one key per app]
    OT[OpenTelemetry spans<br/>no document or query text]

    C --> V
    F --> V
    A --> V
    V --> P --> Q --> R --> K --> I
    Q -- fail --> QU
    I --> D & CH & KW
    CH -. embed bge-small .-> VE
    APP -- POST /v1/search --> S1 & S2
    S1 & S2 --> RR --> CE --> PC --> APP
    Serve -.-> OT
    Ingest -.-> LI
```

## A search, step by step

```mermaid
sequenceDiagram
    autonumber
    participant App as Hotel app (API key)
    participant API as API v1 (FastAPI)
    participant S as Searcher
    participant DB as Postgres + pgvector
    participant M as Open models (CPU)
    App->>API: POST /v1/search {query, property, role}
    API->>API: key hash check; (property, role) must be one the key holds
    API->>S: search(query, principal)
    S->>M: embed query (bge-small, query instruction)
    par keyword leg
        S->>DB: BM25 over chunks the principal may read, current only (top 50)
    and vector leg
        S->>DB: cosine over the same permitted, current chunks (HNSW, iterative scan, top 50)
    end
    S->>S: reciprocal rank fusion (k = 60)
    S->>M: cross-encoder scores for the top rerank_depth
    S->>S: post-check every result: access rule and current version again
    S-->>API: top k chunks, source, edition, date, untrusted_instructions flag
    API-->>App: results (no text in spans or logs)
```

1. The app authenticates with its own key. Keys are stored as SHA-256 hashes and bound to one tenant and a fixed set
   of (property, role) pairs; the caller cannot choose a role it does not hold (ADR 0003).
2. Both search legs apply the access rule **inside the SQL**: tenant, property, role and current version. A chunk
   the principal may not read never enters scoring, so BM25 statistics are computed over permitted chunks only
   (ADR 0004).
3. Fusion and reranking change only the order. The rerank depth (15) is set in `config/platform.toml` and picked on
   dev queries by a rule written before any result (handoff A47, A54). O1 PASS at depth 15 (worst p95 714.5 ms on a
   valid runner); this costs one retrieval miss (d29, a property query); depth 20 measured 970.3 ms.
4. A post-check repeats the access and currency test on every result. In every run so far it removed nothing; if it
   ever does, the dev evaluation fails, because the SQL let something through.
5. Every result carries its source, edition and date, and a flag when its text contains instruction-like content
   aimed at an AI (ADR 0011). Nothing in the platform acts on document text.

## Components

| Component | File | Responsibility |
|---|---|---|
| Catalogue | `src/kplatform/catalog.py`, `data/catalog.toml` | Owner, tenant, properties, roles, classification and version family of every document; incomplete entry = quarantine |
| Connectors | `src/kplatform/connectors.py` | Folder connector with a 60-second poll; the pattern for SharePoint or Drive (**Roadmap**) |
| Parsers | `src/kplatform/parsers.py` | Markdown, text, HTML main content, PDF text layer (no OCR: a scan is quarantined) |
| Quality gate | `src/kplatform/quality.py` | Q1, Q2, Q5 to Q8: no text layer, broken encoding, duplicates, two versions with one date, re-upload of a forgotten document, size; each check is one function |
| PII redaction | `src/kplatform/pii.py`, `src/kplatform/ner.py` | Rules plus spaCy `en_core_web_sm` for names; typed placeholders before chunking, embedding or logging |
| Chunking | `src/kplatform/chunking.py` | Structure-aware (one chunk per section) for the platform; fixed windows for the baseline and an ablation |
| Injection flag | `src/kplatform/injection.py` | Marks instruction-like text; never quarantines, never acts |
| Store | `src/kplatform/store.py`, `db/schema.sql` | One transaction per write; current-version flip, quarantine and forget are atomic |
| In-memory twin | `src/kplatform/memory.py` | Same two legs in NumPy; the parity test holds it to the SQL ranking |
| Search | `src/kplatform/search.py`, `src/kplatform/ranking.py` | Hybrid BM25 + vector, RRF, rerank, post-check; four modes for ablations |
| Models | `src/kplatform/models.py` | `BAAI/bge-small-en-v1.5` (384 dimensions) and a MiniLM cross-encoder, ONNX on CPU through FastEmbed |
| API | `src/kplatform/api.py`, `docs/openapi.json` | Search, ingest, status, forget, lineage, health; contract checked in CI |
| Telemetry | `src/kplatform/telemetry.py` | Allow-listed span attributes only; the query as a salted hash and a length |
| Lineage | `src/kplatform/lineage.py`, `schemas/lineage-event.json` | OpenLineage-style events for ingest, re-index and deletion; ids, hashes, counts |
| Explorer | `explorer/streamlit_app.py`, `explorer/figures.toml`, `src/kplatform/explorer.py` | Read-only app over stored results of real runs; every figure checked against its log row, run and stored file; no search, model or key (ADR 0017) |

## How it is measured

| Question | Script | CI job |
|---|---|---|
| Does it find the right passage, against a naive baseline? | `scripts/eval_dev.py` (62 dev queries, independent oracle, 3 runs) | Dev evaluation (real models) |
| Did a change lose a query or leak anything? | `scripts/dev_gate.py` (A52) | step in the dev evaluation |
| Is a search fast enough (O1)? | `scripts/o1_job.py` (sweep and verdict on one runner, A53) | O1 latency (manual trigger only, at most 6 attempts, A53.1) |
| Ingest latency and freshness (O2, O3) | `scripts/ops_metrics.py` | Operations |
| Does "forget" remove every trace (S6)? | `scripts/verify_forget.py` | Search and forget (real models) |
| Does each guard actually guard? | `scripts/mutation_proof.py`, `tests/mutations.toml` | Planted-bug proofs |
| How does it do on queries it was never tuned on? | `scripts/score_heldout.py` | private repository, once (ADR 0010) |

## Scaling path

What is built runs as one Postgres and one API process with CPU models (`docker compose up`). What would change
with load, in the order it would break:

| Load | What breaks first | Fix |
|---|---|---|
| More queries per second | The cross-encoder: it is most of a search's time on CPU | Lower rerank depth per tenant (the sweep shows the recall cost), batch scoring, or a GPU reranker service (**Roadmap**); a faster reranker at depth 20 would also recover d29 (**Roadmap**) |
| More documents (millions of chunks) | Embedding at ingest (7,811 chunks took 933 s of model time on a CI runner) | Embedding workers behind a queue; vectors cached by model and text hash (already done in CI) |
| More tenants | One HNSW index over all tenants, filtered at query time | Partition by tenant, or one index per large tenant (**Roadmap**) |
| Real identity | Roles come with the app key | OIDC with group claims mapped to roles (**Roadmap**) |
| Managed deployment | Single Postgres | Managed Postgres with pgvector, read replicas for search, encryption at rest for vectors (**Roadmap**) |
