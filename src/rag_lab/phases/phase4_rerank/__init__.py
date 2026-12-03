"""Phase 4: reranking and query transformation.

Chunks (Phase 3, E2a) and first-stage retrieval (Phase 2, hybrid RRF) are unchanged and imported,
not copied: this phase only adds a stage before retrieval (query.py) and one after it (rerank.py).
`diff -ru phase3_chunking phase4_rerank` therefore shows only what is new.

  config.py    Phase4Config(Phase3Config) + query / reranker knobs; reads Phase 3's index
  query.py     HyDE, multi-query, decomposition (LLM, cached per question)
  rerank.py    cross-encoder reranker (sentence-transformers CrossEncoder)
  pipeline.py  transform -> retrieve per query -> RRF over queries -> rerank -> top k -> generate
"""
