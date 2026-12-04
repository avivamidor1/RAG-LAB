"""Phase 7: the adopted system (Phase 6 C1 + Phase 5 graph + Phase 4 R1) served over HTTP.

  uv run uvicorn rag_lab.experiments.phases.phase7_api.app:app --host 127.0.0.1 --port 8000

service.py builds the pipeline once and warms both models; app.py is the FastAPI layer
(POST /ask, POST /search, GET /health) with a concurrency cap, queue and request timeouts, and
error mapping. Phases 1-6 are imported, never modified.
"""
