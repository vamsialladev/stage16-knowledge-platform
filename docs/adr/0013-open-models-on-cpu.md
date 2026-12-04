# 0013: Open embedding and reranking models on CPU through FastEmbed

**Context.** Retrieval must use real models, cost $0, run in GitHub Actions and on a free host with little memory.
PyTorch alone is larger than the free host allows comfortably, and Stage 1 saw Streamlit's file watcher hang on
PyTorch.

**Decision.** FastEmbed (ONNX Runtime, no PyTorch): `BAAI/bge-small-en-v1.5` (384 dimensions, MIT) for embeddings,
through FastEmbed's quantised ONNX build; `Xenova/ms-marco-MiniLM-L-6-v2` (ONNX of an Apache-2.0 cross-encoder) for
reranking. Model files are cached in CI and hashed after download. Default model for any later answer step: Claude
Haiku 5.5 (portfolio default), only in L1 and the optional answer mode.

**Trade-off.** Small models trade quality for speed and memory. A larger embedding model (bge-base, 768 dimensions) is
a measured option for later, as a new registration.

**Result.** To be measured: recall@5 and latency on dev; memory on the free host at M5.
