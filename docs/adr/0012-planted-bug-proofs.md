# 0012: Every guard has a planted bug that a test must catch

**Context.** A guard whose tests pass whether or not the guard works proves nothing. Stages 12 and 14 used a
mutation-proof job: plant one bug per guard, run the tests, require a failure, restore.

**Decision.** `tests/mutations.toml` lists, per guard, a file, an exact text to replace and its replacement.
`scripts/mutation_proof.py` (adapted from Stage 14) applies each one in turn, runs the named tests, requires at least
one failure, restores the file, and fails if `git diff` is not empty at the end. Guards covered at minimum:

| Guard | Planted bug |
|---|---|
| Tenant condition (keyword leg, vector leg, post-check) | condition removed, one per leg |
| Role and property conditions | role check removed; `*` treated as any tenant |
| Current-version condition | `is_current` removed from one leg |
| Version flip | old version not cleared in the transaction |
| PII redaction | one detector skipped; redaction after embedding |
| Deletion | query cache not cleared; keyword statistics not updated |
| Quality gate | each check returns "pass" |
| Injection flag | detector skipped |
| Span hygiene | query text put on a span |
| API key binding | the requested role trusted instead of the key's roles |
| Sealed-file guard | a held-out file allowed in the tree |

**Trade-off.** Planted bugs are chosen by the author; they show the tests can fail, not that every bug is caught.

**Result.** G1 = 100% in the mutation-proof job; the report is a CI artefact.
