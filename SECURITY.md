# Security

> Stage 16 of a simulated client engagement for a fictional hotel group. Personal data in the hotel documents is
> synthetic; the regulatory documents are real public-domain texts. Do not load real personal data into this
> repository, its CI or a public demo.

## Reporting a problem

Email vamsialla.dev@gmail.com with the steps to reproduce. Please do not open a public issue for a leak or a way
around the access rule. I answer within a week.

## What the platform protects, in one table

The full threat model, with actors, entry points and assumptions, is in [docs/threat-model.md](docs/threat-model.md).
Each guard below has a planted-bug proof: a deliberate bug that removes it must make a test fail (ADR 0012;
`tests/mutations.toml`, run by the "Planted-bug proofs" CI job).

| Risk | Guard | Measured |
|---|---|---|
| Cross-tenant or role leakage | Access rule (tenant, property, role, current) inside the SQL of both search legs, then a post-check on every result; deny by default, missing metadata = quarantine (ADR 0004) | Dev evaluation: 0 permission leaks, 0 cross-tenant chunks, 0 post-check removals, every run so far (`results/dev/`) |
| Stale answers | Current-version flag set in the same transaction as the new version (ADR 0006) | 0 superseded results on dev; freshness p95 55.9 s against 5 minutes (`results/ops/`) |
| Personal data in chunks, vectors, caches or logs | Redaction before chunking (rules + small NER model); spans carry ids and counts, never text; query text hashed (ADR 0005, 0007) | 0 planted PII values in results on dev; generated-record recall 96.5% on seed 16, scored once, against 95% (verification log 29) |
| Prompt injection inside documents | Instruction-like text flagged at ingest; nothing in the platform acts on document text (ADR 0011) | 0 unflagged injection chunks on dev |
| Incomplete deletion | One "forget" routine for every store; canary check over database, caches, logs and spans; tombstone blocks re-upload (ADR 0008) | 3 runs, 0 canary hits (verification log 24) |
| Stolen or misused API key | Keys held as SHA-256 hashes, bound to one tenant and fixed (property, role) pairs; constant-time compare; same 401 for every failure; per-key rate limit (ADR 0003) | API tests |
| Poisoned documents | Catalogue entry from a data owner required; quality gate with quarantine; lineage events record who added what (ADR 0009, 0016) | Quality-gate suite |
| Supply chain | Pinned requirements, `pip-audit`, Dependabot; public documents and model files pinned by SHA-256 | CI jobs "Dependency audit", "Gold labels", "Ingest" |
| Sealed held-out questions made public through the Explorer, case study or video | Only the set's hash and aggregate scores leave the private store; the Explorer's data is checked for held-out ids, sealed sources and per-query held-out files; the private store searches every public commit for each sealed question's text (ADR 0017) | `snapshot_problems()` in CI, with planted bugs; private check 2026-12-06: 0 places in 75 commits |
| A public results page that claims more than was measured | Every Explorer figure is checked against its verification-log row, run and stored file; PASS and FAIL follow from the registered marks; no search, model or key in the app (ADR 0017) | `problems()` in CI, with planted bugs |

## OWASP Top 10 for LLM Applications (2025)

| Item | How it applies here | Covered by |
|---|---|---|
| LLM01 Prompt Injection | Indirect injection through document text | Injection flag; documents are data (ADR 0011) |
| LLM02 Sensitive Information Disclosure | Restricted documents and personal data | Access rule in SQL + post-check; redaction before indexing; verified forget |
| LLM03 Supply Chain | Models, packages, documents | Pins, hashes, `pip-audit`, Dependabot, gitleaks |
| LLM04 Data and Model Poisoning | A crafted document ranking first for many queries | Catalogue and quality gate, lineage, source shown with every result |
| LLM05 Improper Output Handling | Chunks shown to people or passed to a model | Chunks returned as data with their source; the optional answer mode quotes them as data (ADR 0015, not built yet) |
| LLM06 Excessive Agency | The platform takes no actions | Read-only retrieval; writes need an admin key |
| LLM07 System Prompt Leakage | No model prompt in the retrieval path | Nothing secret in any prompt; no control depends on one |
| LLM08 Vector and Embedding Weaknesses | Vector search bypassing access control; inversion | Access rule inside the vector query itself; vectors made from redacted text |
| LLM09 Misinformation | Superseded or wrong-property passages | Current-version rule; property scoping; edition and date with every result |
| LLM10 Unbounded Consumption | Floods of searches | Per-key rate limit and query length limit |

## Secrets

- Secrets come only from the environment: `KP_DATABASE_URL`, `KP_KEY_<ID>` for each app key, `KP_TRACE_SALT`.
  `.env` is ignored by git and Docker; `.env.example` lists names only.
- The API refuses a database that is not on localhost unless `KP_ALLOW_REMOTE_DB=1`; tests never touch the network
  or a remote database.
- gitleaks runs in a pre-push hook (`hooks/pre-push`; enable with `git config core.hooksPath hooks`) and in CI;
  GitHub secret scanning and push protection are on. There is no gitleaks allowlist.

## Limits

- Roles come with the app key. There is no per-user identity yet (OIDC with group claims is **Roadmap**).
- The injection flag is a pattern match, not a guarantee. It can miss text and flag harmless text.
- PII recall is measured on generated records that share sentence templates between seeds; an independent set
  written by someone else is the next check (verification log 29, handoff A50).
- No encryption at rest for vectors in this build (**Roadmap** for a managed deployment).
