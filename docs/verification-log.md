# Verification log

> Every number in this repository's documents comes from a row here. Local rows are quick checks on the laptop (no
> model, no database); every reported result comes from a GitHub Actions run, named by its run id.

| # | Date | Where | What was checked | Result |
|---|---|---|---|---|
| 1 | 2026-12-04 | GitHub API | Public repository created; secret scanning and push protection enabled **before the first push** | `secret_scanning: enabled`, `secret_scanning_push_protection: enabled` |
| 2 | 2026-12-04 | GitHub API | Dependabot alerts and security updates enabled | `dependabot_security_updates: enabled` |
| 3 | 2026-12-04 | laptop | First commit `c80cade` pushed; pre-push gitleaks (pinned image v8.30.1) | "gitleaks scanned 1 commit(s), no leaks" |
| 4 | 2026-12-04 | GitHub API | Branch protection on `main`: required check "Secret scan (gitleaks)", admins included, no force push, no deletion | as set; the CI checks are added to the required list once they have run once |
| 5 | 2026-12-04 | laptop | Private store created; commits `10e3f74`, `d8de122` (held-out file), `9ba27ef` (byte-exact attributes) | pre-push gitleaks: "scanned 3 commit(s), no leaks" |
| 6 | 2026-12-04 | laptop | `scripts/fetch_corpus.py --pin`: six documents fetched, SHA-256 pinned in the manifest | sizes in [datasets.md](datasets.md); the two HTML pages re-fetched: identical hashes |
| 7 | 2026-12-04 | laptop | `scripts/check_gold.py` on dev and held-out (pypdf 6.19) | dev "62 queries (52 answer, 10 none); 0 problem(s)"; held-out "40 queries (33 answer, 7 none); 0 problem(s)" |
| 8 | 2026-12-04 | laptop | Held-out file hash; `scripts/check_sealed.py --write-pins --verify` | `7027539c…25fbcc` (blob in the store equals the working file); "OK … the sealed file matches its hash" |
| 9 | 2026-12-04 | laptop | `pytest --cov` (full output kept), `ruff check`, `ruff format --check` | 61 passed, coverage 92.64%; ruff clean |
| 10 | 2026-12-04 | Actions run 47413810430 (PR #1, first push) | All CI jobs | Lint, Tests, Registration, gitleaks passed. **Three failures, all real:** pip-audit found 18 advisories in pypdf 6.19.0 (fixed by 6.21.4); the FTC page's raw bytes differed from the laptop's (Drupal per-render view ids); the link checker got 403 (CDC) and 404 (FDA) on two licence pages that load in a browser |
| 11 | 2026-12-04 | laptop (project `.venv`) | Fixes: pypdf `~=6.21.4`; HTML pinned by the SHA-256 of its `<main>` text (PDFs still by bytes); the two licence pages excluded in `lychee.toml` with the reason. Registration 001 was not merged yet, so its manifest and pins were amended in the same PR | `check_gold`: dev 62/62, held-out 40/40 with pypdf 6.21.4; `check_sealed --verify` OK; 64 tests passed, coverage 92.58%; ruff clean; pip-audit "No known vulnerabilities found" |
| 12 | 2026-12-04 | Actions run 47415106141 | All CI jobs after the fixes | Everything passed except Gold labels: `HTTPError 401` from fda.gov on the first download (the previous run downloaded the same file). Fix: the six public-domain files are committed and CI only verifies their hashes (handoff A14) |
| 13 | 2026-12-04 | laptop | Commit of the six documents | **Blocked by the pre-push gitleaks hook** (rule `generic-api-key`): the raw FTC page carries a Drupal `theme_token`, a public per-render value. Not pushed; no allowlist added. Fix: HTML is stored as its `<main>` text (`<id>.txt`), whose SHA-256 is exactly the pinned value, so no hash changed. `fetch_corpus.py`: all six "ok" (7,501 and 20,569 bytes for the two text files) |
