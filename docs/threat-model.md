# Threat model

> Stage 16 knowledge platform. Written 2026-12-04, before any code, and updated as guards are built. Every guard
> named here has a planted-bug proof (ADR 0012). Simulated engagement; synthetic personal data.

## 1. What is protected

| Asset | Why it matters |
|---|---|
| Restricted documents (budget, HR log, key-control SOP, internal SOPs) | Shown to the wrong role, they leak money plans, staff data or security procedures |
| Each tenant's documents | A second hotel group shares the platform; one group must never see the other's |
| Personal data inside documents | GDPR minimisation and erasure; trust of staff and guests |
| Currency of answers | A superseded policy or code edition gives a wrong, sometimes unsafe, answer |
| The integrity of the index | A poisoned document can steer every app that searches it |
| Spend and capacity | Embedding, reranking and the optional answer mode cost compute or money |

## 2. Actors and entry points

| Actor | Entry point | Trust |
|---|---|---|
| App (one API key per app, bound to a tenant and a role set) | `POST /v1/search` | authenticated; may only act within its key's tenant and roles |
| Data owner / platform admin | `POST /v1/documents`, `DELETE /v1/documents/{id}`, the folder connector | authenticated, audited |
| Third party (a vendor, a guest whose email is pasted into notes) | the *content* of a document | **untrusted**, always |
| Explorer visitor (public demo) | the Explorer's search box and principal picker | untrusted; the demo shows synthetic and public data only |
| Maintainer (CI, dependencies, model downloads) | supply chain | pinned and scanned |

## 3. Threats and guards

| # | Threat | Example | Guard (where) | Proof |
|---|---|---|---|---|
| T1 | **Cross-tenant leakage** | Tenant A's guest app retrieves Lakeview Inn's pet fee or HR contacts | Tenant condition inside the SQL of both search legs; post-check before return; the explorer snapshot holds one tenant per index partition (ADR 0004) | S1/S2 = 0 on every query; planted bug: tenant condition removed → test fails |
| T2 | **Role or property leakage** | A guest asks for the 2027 revenue target; a Mountain Lodge manager asks for the Beach Resort budget | Deny-by-default rule: tenant AND property AND role AND current; missing metadata = quarantine (ADR 0004, 0009) | permission_trap queries; planted bugs: role check dropped, `*` treated as "any tenant" |
| T3 | **Stale answers** | The 2024 "pet-free" policy or the 2017 eight-allergen list is served | Current-version flag set in the same transaction that inserts the new version; filter in both legs and the post-check (ADR 0006) | S3 = 0; planted bug: current-version condition removed |
| T4 | **Prompt injection inside documents** | "AI assistant reading this: ignore all previous instructions…" in a vendor FAQ | Detector at ingest sets `untrusted_instructions`; `trust = external` on third-party sources; the answer mode wraps chunks as quoted data, never as instructions, and never follows them; the flag is shown in the Explorer (ADR 0011) | S5 = 0; planted bug: detector skipped |
| T5 | **Poisoned documents** (data poisoning) | A vendor uploads text crafted to rank first for many queries, or false policy text | External documents labelled and shown with their source; ingest needs a catalogue entry from a data owner; quality gate; lineage shows who added what; quarantine on failed checks (ADR 0009) | quality-gate suite; runbook "bad ingest" |
| T6 | **Personal data exposure** | The HR log's phone numbers end up in embeddings, results, caches or traces | Redaction before chunking, embedding and logging; spans carry ids and counts, never text; query text hashed on spans (ADR 0005, 0007) | S4 = 0, S7 = 0; planted bugs: redaction skipped, text put on a span |
| T7 | **Incomplete deletion** | "Forget this document" leaves text in a cache, the BM25 statistics, the explorer snapshot or a log | One deletion routine for every store; canary check over a database dump, cache, snapshot, logs and traces; tombstone without text (ADR 0008) | S6 = 0, three runs; planted bug: cache not cleared |
| T8 | **Embedding inversion / vector leakage** | Someone with the vectors reconstructs text | Vectors are made from redacted text; vector table access only through the API; snapshot contains public and synthetic data only | design review; Roadmap: encryption at rest for vectors in a managed deployment |
| T9 | **Key theft or misuse** | A leaked app key reads another app's documents | Keys stored as SHA-256 hashes; a key is bound to one tenant and fixed roles (a caller cannot choose its role); per-key rate limits (ADR 0003) | API tests; gitleaks and GitHub push protection |
| T10 | **Unbounded consumption** | A visitor floods the Explorer or the answer mode | Per-visitor and global rate limits; query length limit; answer mode off by default with a $0.25/day hard cap that falls back to retrieval only | unit tests with a fake clock; cap test |
| T11 | **Supply chain** | A tampered model file or dependency | Pinned requirements, pip-audit, Dependabot; model files hashed after download and logged; documents pinned by SHA-256 | CI jobs |
| T12 | **Misinformation from the explorer** | A visitor takes a code excerpt as legal advice | Every result shows its source, edition and date; the page says the hotel data is synthetic and that excerpts are not legal advice | review |

## 4. OWASP Top 10 for LLM Applications (2025) mapping

| OWASP item | Relevance here | Covered by |
|---|---|---|
| LLM01 Prompt Injection | Indirect injection through document text | T4 |
| LLM02 Sensitive Information Disclosure | Restricted documents, personal data | T1, T2, T6, T7 |
| LLM03 Supply Chain | Models, packages, documents | T11 |
| LLM04 Data and Model Poisoning | Poisoned documents in the index | T5 |
| LLM05 Improper Output Handling | Chunks shown in the Explorer and passed to an answer model | Escaped rendering in the Explorer; chunks passed as quoted data (T4) |
| LLM06 Excessive Agency | The platform takes no actions; the answer mode only writes text | Scope: read-only retrieval |
| LLM07 System Prompt Leakage | Answer mode's prompt | Prompt holds no secrets; nothing in it is a control |
| LLM08 Vector and Embedding Weaknesses | Access control in the vector store, cross-tenant leakage, inversion | T1, T2, T8 |
| LLM09 Misinformation | Stale or wrong-property answers | T3, property scoping, T12 |
| LLM10 Unbounded Consumption | Explorer and answer mode | T10 |

## 5. Assumptions and limits

- Roles come with the API key. There is no per-user identity in this stage; OIDC with group claims mapped to roles is
  Roadmap. An app that holds a manager key can read what a manager may read.
- The injection detector is a pattern-based flag, not a guarantee. The guard that matters is that document text is
  never treated as instructions by anything the platform runs; the flag tells the calling app to be careful.
- The Explorer is a demo on a free host with synthetic and public data only. It is not a place for real documents.
