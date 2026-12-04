"""`QdrantBackend`: Phase 5's `SearchBackend` interface over a Qdrant collection.

  dense(vec, k, flt)    query_points on the "dense" vector (exact or HNSW, optionally int8 + rescore)
  sparse(text, k, flt)  query_points on the "bm25" sparse vector with the query's term ids, weight 1.0
  fetch(flt, limit)     scroll with the filter, in point-id (= index) order
  hybrid(...)           fusion=server only: one query_points call, two prefetches, Qdrant's RRF
                        (with k + 1: Qdrant ranks from 0, Phase 2 from 1)

A `SearchFilter` becomes a Qdrant `Filter` with the NumPy mask's semantics: every non-empty field
must match, and `editions` keeps chunks without an edition (stored as "").

Chunks still come from the Phase 3 index on disk (the reranker and generator need their text);
the payload holds them too, so a later phase can serve from Qdrant alone.
"""

import numpy as np
from qdrant_client import QdrantClient, models

from rag_lab.core.types import Chunk
from rag_lab.experiments.phases.phase3_chunking.bm25 import BM25Index
from rag_lab.experiments.phases.phase5_routing.backend import SearchFilter
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config
from rag_lab.experiments.phases.phase6_qdrant.indexer import DENSE, SPARSE


def to_qdrant_filter(flt: SearchFilter | None) -> models.Filter | None:
    if not flt:
        return None
    must = []
    for key, values in (("source", flt.sources), ("edition", flt.editions), ("group", flt.groups), ("kind", flt.kinds)):
        if values:
            allowed = [*values, ""] if key == "edition" else list(values)  # "" = no edition: never filtered out
            must.append(models.FieldCondition(key=key, match=models.MatchAny(any=allowed)))
    return models.Filter(must=must)


class QdrantBackend:
    def __init__(self, client: QdrantClient, cfg: Phase6Config, chunks: list[Chunk], bm25: BM25Index):
        self.client, self.cfg, self.chunks, self._bm25 = client, cfg, chunks, bm25
        self.collection = cfg.collection_name
        n = client.count(self.collection, exact=True).count
        if n != len(chunks):
            raise ValueError(f"collection {self.collection} has {n} points, the index {len(chunks)} chunks: "
                             f"run `python -m rag_lab.experiments.phases.phase6_qdrant.indexer` for this config")
        quant = (models.QuantizationSearchParams(rescore=True, oversampling=cfg.quant_oversampling)
                 if cfg.quantization == "int8" else None)
        exact = cfg.search == "exact"
        self.params = models.SearchParams(exact=exact, hnsw_ef=None if exact else cfg.hnsw_ef, quantization=quant)

    # ------------------------------------------------------------------ queries
    def sparse_query(self, text: str) -> models.SparseVector | None:
        ids = self._bm25.query_terms(text)
        return models.SparseVector(indices=ids, values=[1.0] * len(ids)) if ids else None

    def dense(self, query_vec, k, flt=None):
        if k <= 0:
            return []
        res = self.client.query_points(self.collection, query=np.asarray(query_vec, dtype=np.float32).tolist(),
                                       using=DENSE, limit=k, query_filter=to_qdrant_filter(flt),
                                       search_params=self.params, with_payload=False)
        return [(int(p.id), float(p.score)) for p in res.points]

    def sparse(self, text, k, flt=None):
        q = self.sparse_query(text)
        if q is None or k <= 0:
            return []  # no query term in the vocabulary: BM25 returns nothing (as in Phase 3)
        res = self.client.query_points(self.collection, query=q, using=SPARSE, limit=k,
                                       query_filter=to_qdrant_filter(flt), with_payload=False)
        return [(int(p.id), float(p.score)) for p in res.points if p.score > 0]

    def fetch(self, flt, limit):
        out, offset, qf = [], None, to_qdrant_filter(flt)
        while len(out) < limit:
            pts, offset = self.client.scroll(self.collection, scroll_filter=qf, limit=min(limit - len(out), 1000),
                                             offset=offset, with_payload=False, with_vectors=False)
            out += [int(p.id) for p in pts]
            if offset is None:
                break
        return out

    def hybrid(self, query_vec, text: str, n: int, candidates: int = 50, rrf_k: int = 60,
               flt: SearchFilter | None = None) -> list[tuple[int, float]]:
        """Server-side version of Phase 5's hybrid(): same depths, RRF computed by Qdrant.

        Qdrant counts ranks from 0 (score = 1 / (k + rank0)), Phase 2's rrf() from 1
        (1 / (k + rank1)), so Qdrant's k = ours + 1 gives identical scores (checked on v1.20.3)."""
        m, qf = max(n, candidates), to_qdrant_filter(flt)
        prefetch = [models.Prefetch(query=np.asarray(query_vec, dtype=np.float32).tolist(), using=DENSE, limit=m,
                                    filter=qf, params=self.params)]
        q = self.sparse_query(text)
        if q is not None:
            prefetch.append(models.Prefetch(query=q, using=SPARSE, limit=m, filter=qf))
        res = self.client.query_points(self.collection, prefetch=prefetch, query=models.RrfQuery(rrf=models.Rrf(k=rrf_k + 1)),
                                       limit=n, with_payload=False)
        return [(int(p.id), float(p.score)) for p in res.points]
