"""Phase 1 — naive RAG baseline.

    fixed 510-token windows (64 overlap) -> bge-small-en-v1.5 (local)
    -> exact cosine top-5 over a numpy matrix -> gpt-4.1-mini, grounded prompt with [S#] citations

Files:
  config.py      every knob of this phase
  chunking.py    fixed token windows
  index.py       build / load the index (CLI)
  retrieval.py   exact dense search
  generation.py  prompt + citation parsing
  pipeline.py    the Pipeline the eval harness runs
"""
