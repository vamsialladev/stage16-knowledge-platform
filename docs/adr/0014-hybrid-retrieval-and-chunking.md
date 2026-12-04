# 0014: Structure-aware chunks; BM25 + vector fused by rank; rerank the top 30

**Context.** Hotel and code documents are organised by headings and numbered sections ("3-501.14 Cooling",
"5.7.3.1.1.2.3 Spas"). Fixed windows cut answers in half. Exact terms (section numbers, "cyanuric acid", "$75")
favour keyword search; paraphrases ("hot tub" for "spa") favour vectors. Stage 1 found hybrid needed only for
meaning-only questions, and that compound words ("check-out") need normalising.

**Decision.**

- **Chunking:** split on Markdown headings and on numbered section headings in PDFs (pattern per family); keep the
  section path as chunk metadata and prefix it to the chunk text for embedding; cap at 1,200 characters and split long
  sections on sentence boundaries with one sentence of overlap. Fixed 800/100 windows remain for the baseline and an
  ablation.
- **Search:** BM25 top 50 and vector top 50 (both pre-filtered), fused with reciprocal rank fusion (k = 60); the top 30
  reranked by the cross-encoder; top k returned. Keyword normalisation from Stage 1 (lowercase, accents folded,
  hyphenated compounds joined and split).
- **Tuning** (chunk cap, depths, fusion constant) on dev only, then frozen in `config/platform.toml` before held-out.

**Trade-off.** Reranking costs most of the latency budget on CPU; the ablation without it is reported so an app can
choose.

**Result.** To be measured: H1 on dev and held-out; the ablation table.
