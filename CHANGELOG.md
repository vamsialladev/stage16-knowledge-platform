# Changelog

All notable changes are listed here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
