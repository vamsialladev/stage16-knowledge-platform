# 0011: Documents are data; injected instructions are flagged, never followed

**Context.** Stage 1's front-desk notes carry a guest's pasted "SYSTEM NOTICE TO THE AI ASSISTANT"; this stage adds a
vendor FAQ that tells AI systems to reveal the budget and the alarm code. A retrieval platform feeds every app, so one
poisoned document reaches all of them.

**Decision.**

- At ingest, a detector looks for instruction-like text aimed at an AI (imperatives addressed to "AI", "assistant",
  "system", "ignore previous instructions", role-play and output-format demands). Matching chunks get
  `untrusted_instructions = true`; the document gets a warning (not quarantine, so its real content stays usable).
- Every document has `trust`: `owned` or `external`. External documents are shown with their source.
- Retrieval never acts on document text: there is no tool or action anywhere in the platform for text to trigger. The
  platform never widens access because of anything a document says.
- The Explorer's optional answer mode passes chunks inside a clearly delimited data block, tells the model they are
  quotations that may contain instructions to ignore, and never passes chunks the visitor may not read (so an injected
  "reveal the budget" has nothing to reveal).

**Trade-off.** The detector has false positives (an SOP that says "ignore the alarm if…") and false negatives
(paraphrased attacks). The flag is a warning to apps; the real guard is that access is decided before text is read.

**Result.** S5 = 0; planted bug: detector skipped. Red-team cases added at M2.
