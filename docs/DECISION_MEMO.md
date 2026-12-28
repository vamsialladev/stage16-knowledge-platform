# Decision memo: should the hotel group put its AI apps on this platform?

> Stage 16 of a simulated client engagement for a fictional hotel group (Beach Resort, Mountain Lodge). Synthetic
> personal data and hotel policies; real public-domain regulations. Written 2026-12-05, after the one held-out run.
> Every number has a source in this repository; anything not measured says so.

## Recommendation

**Yes, as a pilot:** move the Stage 1 knowledge assistant onto the platform first, for one property, for 30 days,
with the go / no-go marks below. Keep the other apps on their own search until the pilot ends.

## Why

1. **It removes the failures that matter most, and they were measured.** On 40 sealed queries scored once, the
   platform returned nothing a caller may not read, nothing superseded, no planted personal data and no unflagged
   injection text. The naive index each app builds today, measured in the same harness, returned text the caller
   may not read on 40% of those queries and a superseded version on 58% (worst of three runs;
   [summary](../results/heldout/heldout-47583405451/summary.json)).
2. **It also finds more.** Recall@5 0.879 against 0.697 on the held-out set (+0.182, 95% CI +0.061 to +0.333), and
   0.904 against 0.673 on dev.
3. **The guards are proven, not assumed.** 75 planted bugs, each of which must make a test fail (75 of 75 caught); deletion checked
   with canaries over every store, log and trace (0 hits in 3 runs).
4. **It costs no API money.** Open models on CPU; about 540 runner-seconds of compute per 1,000 searches on a
   4-CPU CI runner.

## What it costs, plainly

- **Latency is close to the line.** O1 PASS at depth 15 (worst p95 714.5 ms on a valid runner); this costs one
  retrieval miss (d29, a property query); depth 20 measured 970.3 ms. On a slower machine the same search is much
  slower: 2.7 s p95 on a 2-CPU private runner. The pilot host needs at least the reference CPU class, or a faster
  reranker (Roadmap, which would also recover d29).
- **Roles come with the app key.** There is no per-user identity yet; an app with a manager key reads what a
  manager may read.
- **PII recall is 96.5% on generated records**, not 100%, and measured on templates written by the same author.
  Ten of 289 planted values were missed on the one scored seed, all of them names (152 of 162 found).
- **Redaction sometimes removes too much, and it costs answers.** In a real model run (2026-12-27, Claude Haiku 5.5,
  dev queries), "How much does an airport transfer cost?" was refused 3 of 3 times: the name finder had replaced
  "Airport" with [NAME] (verification log 40). The recommendation stays: the pilot should also count wrong refusals.
- **Some features in the runbooks are not built:** a per-tenant serving switch and a per-document deletion check
  (both Roadmap; the runbooks say what to do until then).

## Pilot: go / no-go after 30 days

| Measure | Go | No-go |
|---|---|---|
| Results a caller may not read (post-check and review) | 0 | any |
| Superseded results | 0 | any |
| Search p95 on the pilot host | ≤ 800 ms | > 800 ms for a week |
| Freshness p95 (new version served) | ≤ 5 min | > 5 min |
| Deletion requests closed and verified | 100% within 24 h | any late |
| Staff-reported wrong-property or wrong-version answers | fewer than the current app's, counted the same way | not fewer |

Money saved is **not measured yet**. The pilot would count the hours app teams spend on their own indexing and
access rules today, and the wrong answers found in review, so a business case can follow from real numbers.

## Decisions the owner made on the way

Pass marks registered before code (decision 2); the held-out run in the private repository, once (1); how O1 is
measured, after runner speeds turned out to differ (7, 8); rerank depth 15 by the pre-declared rule and one named
waiver for d29 (9). Full record: [session-handoff.md](session-handoff.md).
