# 0006: Version families; superseded versions never served

**Context.** Real documents come in editions (Food Code 2017 and 2022, MAHC 2023 and 2024) and policies get replaced
(the Beach Resort's 2024 and 2026 policies). A file name like `policies_2024_OLD.md` is not a reliable signal.

**Decision.**

- Every document belongs to a **family** and has an **effective date** (catalogue). The newest effective date in a
  family is current. Two versions with the same date in one family are rejected at ingest.
- Inserting a new version and clearing `is_current` on the old one happen in **one transaction**; the search query
  requires `is_current`. There is no moment when both or neither are served.
- Superseded versions stay in the database, unsearchable, for the audit retention period (ADR 0008), then are purged.
- A document whose effective date is in the future is stored but not current until that date (checked at query time
  against the platform clock).
- Freshness: the folder connector polls every 60 seconds (configurable). Freshness lag = poll wait + ingest time; the
  SLO is p95 ≤ 5 minutes.

**Trade-off.** "Newest effective date wins" is wrong when an old edition is still the one a jurisdiction has
adopted (many health departments adopt the Food Code years late). The catalogue can pin a family to a specific
edition per tenant; that override is Roadmap, and the limit is written in the README.

**Result.** S3 = 0 on every query; the freshness simulation; planted bug: `is_current` dropped from the keyword leg.
