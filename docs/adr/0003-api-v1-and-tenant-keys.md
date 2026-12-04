# 0003: API v1 and tenant-bound app keys

**Context.** The other stages' apps (knowledge assistant, guest agent, voice triage) should call one service rather
than each keeping an index. Stage 12's gateway already solved app identity: one key per app, stored as a SHA-256
hash, with quotas.

**Decision.**

- FastAPI service, versioned under `/v1`, contract committed as OpenAPI and checked in CI:
  `POST /v1/search` (query, property, optional filters, k), `POST /v1/documents` (ingest with catalogue entry),
  `DELETE /v1/documents/{id}` (forget), `GET /v1/documents/{id}` (status, version, quality result),
  `GET /v1/lineage/{id}`, `GET /v1/health`.
- Each key is bound to **one tenant and a fixed set of roles and properties**. A search names the property and role
  it acts for, and the platform refuses any it is not bound to; the caller cannot widen its own access.
- Keys stored as SHA-256 hashes (pattern reused from Stage 12 `tenants.py`); per-key rate limits; admin keys
  (ingest, forget) are separate from app keys.
- Every result carries document id, family, edition, effective date, source, classification, `untrusted_instructions`
  and the chunk's section path, so an app can cite it.

**Trade-off.** Roles per key, not per user: an app holding a manager key can read what managers read. Real users
with OIDC group claims are Roadmap.

**Result.** To be shown by contract tests and the permission tests through the API.
