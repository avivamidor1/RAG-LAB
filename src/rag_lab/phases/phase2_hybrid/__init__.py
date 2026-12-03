"""Phase 2 — hybrid search: BM25 (lexical) + dense, fused.

    same chunks and embeddings as Phase 1 (its index is reused, not rebuilt)
    -> dense top-50 (bge-small)  +  BM25 top-50 (sparse, exact terms)
    -> fusion (RRF or weighted) -> top-5 -> gpt-4.1-mini, same prompt as Phase 1

Only retrieval changes, so any difference against Phase 1 is caused by retrieval.

Files:
  config.py      every knob of this phase (retrieval mode, analyzer, k1/b, fusion)
  bm25.py        analyzers + a BM25 index on a scipy sparse matrix
  fusion.py      reciprocal rank fusion and weighted (min-max) score fusion
  retrieval.py   dense search (as Phase 1) + the hybrid retriever
  index.py       build / load the BM25 indexes (CLI); loads Phase 1's dense index
  generation.py  unchanged copy of Phase 1
  pipeline.py    the Pipeline the eval harness runs

No chunking.py: chunks come from Phase 1's index by design (see config.dense_index).
"""
