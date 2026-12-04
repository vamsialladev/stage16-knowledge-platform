# 0001: Plan, baseline and pre-registration before any pipeline code

**Context.** Earlier stages showed how easily a system's author flatters it: Stage 12 scored 60/60 on dev and 19/40
on held-out; Stage 1's first eval said 96–98% while first-time visitors succeeded 43% of the time. A knowledge
platform is easy to "win" against a weak or moved baseline.

**Decision.** The plan, the naive baseline's definition, the metrics, the pass marks, the minimum effect size, the
scoring oracle and both query sets are committed and merged before any pipeline code. The held-out set is sealed
(ADR 0010). Pinned files are hashed in `eval/pins.sha256`; CI fails if one changes without a new registration.

**Trade-off.** Some marks are guesses before anything is measured (recall ≥ 0.75, latency ≤ 800 ms). If they turn out
unrealistic, they are reported as FAIL, not moved.

**Result.** To be judged at M4: whether the held-out numbers fall inside the dev intervals.
