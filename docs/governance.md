# Governance mapping: NIST AI RMF, ISO/IEC 42001, GDPR

> Stage 16 knowledge platform. Design-level mapping in the format of Stage 13's governance document; it is not legal
> advice and not a certification claim. Simulated engagement; synthetic personal data.

## 1. What this system is

A retrieval platform that ingests the hotel group's documents and real public regulations, and returns permitted,
current passages to the group's AI apps. It does not make decisions about people and takes no actions. Its main risks
are information risks: disclosure, stale or wrong-scope information, and personal data that cannot be found or
erased.

## 2. NIST AI RMF 1.0

| Function | What the platform does | Evidence |
|---|---|---|
| **Govern** | Data owners decide access per document in the catalogue; deny by default; decisions recorded as ADRs; marks registered before results | [catalog.toml](../data/catalog.toml), [adr/](adr/), [preregistration](../eval/preregistration.md) |
| **Map** | Users, assets, actors and threats listed; context of use (internal apps, a public demo with synthetic data) stated | [plan.md](plan.md), [threat-model.md](threat-model.md) |
| **Measure** | Recall, leak, stale, PII, injection and deletion metrics with confidence intervals; independent oracle; sealed held-out; planted-bug proofs | [marks.toml](../eval/marks.toml), CI reports |
| **Manage** | SLOs with error budgets; runbooks for bad ingest, leaks and deletion; fail-closed switches; quarantine | [slos.md](slos.md), [runbooks/](runbooks/) |

## 3. ISO/IEC 42001:2023 (AI management system): where each relevant control lives

| Area | Here |
|---|---|
| AI policy and roles (data owner, platform team, privacy lead) | [plan.md](plan.md) §2; runbooks name who acts |
| Risk assessment and treatment | [threat-model.md](threat-model.md) with a guard and a proof per threat |
| AI system impact assessment | §1 above; the Explorer states that its hotel data is synthetic |
| Data for AI systems: provenance, quality, preparation | [datasets.md](datasets.md) (sources, licences, hashes); quality gate (ADR 0009); lineage (ADR 0016) |
| Information for interested parties | Every result carries source, edition, date and trust; README limits |
| Use of AI systems, monitoring, incident handling | SLOs, traces without text (ADR 0005), [leak-report](runbooks/leak-report.md) |
| Third-party and supplier relationships | Model and library licences recorded; pinned dependencies; external documents marked `trust = external` |

## 4. GDPR (design level)

| Principle / right | Article | How the design meets it | Limit |
|---|---|---|---|
| Data minimisation | 5(1)(c) | Personal data redacted before chunking, embedding and logging; queries hashed on spans | Redaction can remove what HR legitimately needs; role-scoped unredacted access is Roadmap |
| Storage limitation | 5(1)(e) | Retention per classification: superseded 365 days, quarantine 30 days, query logs 30 days | Backups and CI artefacts follow their own expiry (named in the runbook) |
| Integrity and confidentiality | 5(1)(f), 32 | Deny by default; tenant isolation; keys stored as hashes; secrets never committed | Roles per app key, not per user |
| Right to erasure | 17 | "Forget this document", verified by a canary across every store, cache, snapshot, log and trace; tombstone without text | The data owner's source file and old backups are outside the platform |
| Data protection by design and by default | 25 | Every rule above is the default; nothing is opened by configuration | |
| Breach notification | 33 | Leak runbook: contain, assess, tell the privacy lead; 72-hour clock named | |
| Response time to data subjects | 12(3) | Deletion runbook part B: one month | |

## 5. What this document does not claim

No certification, no legal opinion, no real personal data processed. The public demo holds only public-domain
documents and synthetic data.
