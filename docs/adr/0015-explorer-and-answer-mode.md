# 0015: Explorer on a free host from a snapshot; answer mode off by default with a hard cap

> **Status (2026-12-06):** the live-search Explorer below is superseded by
> [ADR 0017](0017-explorer-from-stored-results.md) (stored results only, owner's Phase 3 brief); it is Roadmap. The
> answer mode is still off and still needs the owner's approval.

**Context.** Visitors should run real searches and see the permission filter work, at $0, on Streamlit Community
Cloud (as Stages 1–3), which has no Postgres and little memory. An optional answer mode with Claude costs money on a
public page.

**Decision.**

- The Explorer embeds each visitor query live with the same model and runs the same ranking through the in-memory
  backend (ADR 0002), over a **snapshot** exported by CI from the Postgres index: chunk text (redacted), vectors,
  keyword statistics and access metadata, partitioned by tenant, with a SHA-256 manifest checked at start-up. The
  snapshot is committed by pull request from a CI run (its run id recorded).
- The visitor picks a tenant, property and role; every result shows why it was allowed (which rule), and a "what you
  cannot see" panel lists how many chunks were excluded by tenant, property, role and version, without their text.
- Measured results (dev and held-out, with CIs) are shown with **Source** buttons linking to the report files.
- **Answer mode:** behind `ANSWER_MODE=on`, with a separate key the owner sets in the host's secrets; a hard daily cap
  of $0.25 enforced in code before every call (estimated worst-case cost reserved first), per-visitor rate limits,
  automatic fallback to retrieval only at the cap, and the remaining budget shown on screen. **Off by default;
  turning it on needs the owner's approval.**
- No analytics in the app (portfolio rule).

**Trade-off.** The snapshot is a copy that must be rebuilt when documents change and deleted documents must be removed
from it (part of the deletion routine, ADR 0008). The free host sleeps; the README says it may take about 30 seconds
to wake.

**Result.** At M5: start-up memory and query latency on the host; a CI smoke test of the app.
