"""Phase 3: structure-aware chunking with contextual headers.

Retrieval is Phase 2's winner (dense + BM25, fused with RRF), unchanged; only the chunks change.

  config.py      chunker per source + headers on/off; each variant is its own index folder
  structure.py   the chunkers (rulebook sections, LARC rows/suppliers, Reddit comments,
                 Wikipedia cleanup), headers and the readable `display` of LARC rows
  windows.py     Phase 1's token windows (copied), used by the "windows" chunkers
  index.py       build one variant (embeddings from the shared cache) + `--report DOC_ID`
  pipeline.py    load a variant's index, retrieve, answer
  generation.py  Phase 1's prompt; sources introduced by their chunk headers
  bm25.py, fusion.py, retrieval.py   unchanged copies from Phase 2

See LAB_NOTES "Phase 3" for the plan, hypotheses and results.
"""
