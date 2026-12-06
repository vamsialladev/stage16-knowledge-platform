# Runbook: leak report

**When:** anyone reports that an app showed a document they should not see; the post-check logged a removal
(ADR 0004); the CI oracle reported a leak; or a cross-tenant result is suspected.

1. **Contain first (minutes).** Fail closed for the scope affected. A per-tenant or per-document `serving = off`
   switch in the admin API is **Roadmap** (not built in this stage); until it exists, revoke the affected app keys
   (remove their `KP_KEY_*` value and restart the API: a key with no value cannot authenticate). Those apps then
   get nothing instead of possibly the wrong thing. Do not delete anything yet; evidence is
   needed.
2. **Capture evidence without copying text.** From the report: trace id, time, app key id (not the key), principal
   (tenant, property, role), document ids returned. Spans hold ids and hashes only.
3. **Reproduce** with the same principal against a staging copy, and run the oracle (`eval/oracle.py`) on the returned
   ids. Decide: real leak (the rule was broken), catalogue error (the rule was right but the access entry was wrong),
   or no leak (the reporter may read it).
4. **Fix:**
   - Rule broken: write a failing test and a planted bug for the case, fix, and require the mutation-proof job green.
   - Catalogue wrong: the data owner corrects the entry; re-ingest; confirm with a search as the affected principal.
5. **Assess impact.** From API logs (hashed queries, ids): which keys received the document, how often, since when.
   Personal data involved? Then it is a possible personal data breach: tell the privacy lead at once; under GDPR
   Article 33 a notifiable breach goes to the supervisory authority within 72 hours of becoming aware of it.
6. **Restore** serving only after the fix is deployed and the CI leak metric is zero.
7. **Write up** (blameless): timeline, cause, fix, the new test. Link it in the operations log.
