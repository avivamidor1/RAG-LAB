"""Phase 6 pipeline: Phase 5's graph with first-stage search served by Qdrant.

Everything else (router, filters, reranker, grader, generator, tracing) is Phase 5's, unchanged.
If Qdrant can't be reached, or the collection doesn't match the index, the pipeline says so and
falls back to Phase 5's NumpyBackend (`describe()["backend"]` records which one ran).
"""

import sys

from qdrant_client import QdrantClient

from rag_lab.experiments.phases.phase3_chunking.fusion import rrf
from rag_lab.experiments.phases.phase5_routing.graph import RAGGraph
from rag_lab.experiments.phases.phase5_routing.pipeline import Phase5Pipeline
from rag_lab.experiments.phases.phase6_qdrant.backend import QdrantBackend
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config


class Phase6Graph(RAGGraph):
    """Phase 5's graph; the first stage calls the backend's server-side fusion when configured."""

    def _first_stage(self, queries, n, flt):
        backend = self.p.backend
        if not (self.cfg.fusion == "server" and isinstance(backend, QdrantBackend)):
            return super()._first_stage(queries, n, flt)
        lists = [backend.hybrid(self._embed(q), q.bm25_text, n, self.cfg.candidates, self.cfg.rrf_k, flt)
                 for q in queries]
        if len(lists) == 1:
            return [i for i, _ in lists[0]]
        return [i for i, _ in rrf([[i for i, _ in hits] for hits in lists], k=self.cfg.rrf_k)[:n]]


class Phase6Pipeline(Phase5Pipeline):
    name = "phase6_qdrant"
    config_cls = Phase6Config

    def __init__(self, cfg: Phase6Config | None = None, qdrant_client: QdrantClient | None = None, **kwargs):
        cfg = cfg or Phase6Config()
        super().__init__(cfg, **kwargs)  # loads the Phase 3 index and builds the NumpyBackend
        self.backend_note = "numpy (configured)"
        if cfg.backend == "qdrant":
            try:
                client = qdrant_client or QdrantClient(url=cfg.qdrant_url, prefer_grpc=cfg.prefer_grpc, timeout=30)
                self.backend = QdrantBackend(client, cfg, self.backend.chunks, self.backend._bm25)
                self.backend_note = f"qdrant {cfg.qdrant_url} collection {cfg.collection_name}"
            except Exception as e:  # unreachable, missing or incomplete collection
                self.backend_note = f"numpy (FALLBACK: qdrant unavailable: {type(e).__name__}: {e})"
                print(f"WARNING: {self.backend_note}", file=sys.stderr)
        self.graph = Phase6Graph(self)

    def describe(self) -> dict:
        return {**super().describe(), "backend_note": self.backend_note}

