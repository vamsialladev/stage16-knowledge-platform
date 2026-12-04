# 0010: Held-out queries in a private store repository, scored once in its own CI

**Context.** This repository is public, so anything in it (or in its CI logs and artefacts) is public. Stage 14 kept
its sealed split in a local folder; this stage was asked for a private store repository. Heavy runs belong in CI,
not on the laptop.

**Decision.**

- The 40 held-out queries live only in `vamsialladev/stage16-knowledge-platform-sealed` (private; gitleaks pre-push
  hook; `.gitattributes` keeps the bytes exact). This repository holds only the SHA-256 (`eval/sealed.sha256`), and
  a CI check fails if any held-out-looking file is ever tracked here.
- The held-out run is a manually triggered workflow **in the private repository**. It checks out this repository at a
  pinned commit (the frozen configuration), verifies the hash, builds the index with the same code, scores once, and
  uploads aggregate numbers and per-query pass/fail by id. Those come back here by pull request.
- `scripts/score_heldout.py` refuses to run when a held-out report already exists.

**Trade-off.** The run uses private Actions minutes (estimated 15). Someone with access to the private repository
can read the queries; only the owner has access.

**Result.** The held-out report, with the run id and the commit it scored.
