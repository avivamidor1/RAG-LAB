"""Phase 6: the production search backend. Phase 5's first-stage search moves from NumPy arrays
into a Qdrant collection running in Docker (docker-compose.yml), behind the same SearchBackend
interface: indexer.py loads the Phase 3 index, backend.py searches it (exact or HNSW, client- or
server-side fusion, optional int8 quantization, baked or query-time IDF). Phases 1-5 are imported,
never modified.
"""
