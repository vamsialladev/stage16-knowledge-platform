# 0007: Personal data detected and redacted at ingest

**Context.** Once text is embedded and cached it is hard to find and delete. Most questions the apps ask do not need
names, phone numbers or card numbers.

**Decision.**

- Detection runs after parsing and **before** chunking, embedding, keyword statistics and any log. Detected values are
  replaced by typed placeholders (`[NAME]`, `[EMAIL]`, `[PHONE]`, `[CARD]`, `[EMPLOYEE_ID]`, `[DATE_OF_BIRTH]`).
- Detectors: patterns for emails, phone numbers (North American and E.164), card numbers (Luhn-checked), dates of
  birth after a cue, employee ids by tenant pattern; names from a small open NER model plus cue words ("Mr.",
  "lifeguard", "from <Name>:"). Every detector is measured on the planted synthetic values and on a seeded set of
  generated records.
- The raw text is not stored by the platform. The data owner's source file remains the source of truth (and the
  place a person's erasure request must also reach: runbook "deletion request").
- Redaction counts per document are recorded (no values).

**Trade-off.** Redaction can remove what a legitimate HR question needs ("which lifeguard was hurt?" returns
`[NAME]`). Role-scoped unredacted access is Roadmap; the stage prefers minimisation. Public documents get
over-redacted (the DOJ information line); this is counted, not hidden.

**Result.** G3 recall ≥ 0.95 and S4 = 0; planted bug: redaction skipped for one detector.
