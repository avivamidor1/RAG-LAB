"""The served search path: hybrid first stage, then the cross-encoder rerank.

  question -> embed (bge-small, query prefix) -> hybrid top `rerank_depth`
           -> MiniLM rerank against the question -> top k

`hybrid` is Qdrant's server-side RRF when the backend is Qdrant and fusion=server (C1), otherwise
Phase 2's client-side rrf() over the backend's dense and sparse lists. With the same config this
returns what Phase6Graph returns with every Phase 5 node off (G0 checks it on 92/92).

`build_backend` connects to Qdrant and falls back to the in-memory NumPy arrays if it can't, and
says which one it got.
"""

import sys
import time
from dataclasses import dataclass, field

from qdrant_client import QdrantClient

from rag_lab.core.config import RERANKERS, RAGConfig
from rag_lab.core.embeddings import Embedder
from rag_lab.core.types import Chunk, RetrievedChunk
from rag_lab.retrieval.backends import NumpyBackend, SearchFilter, hybrid
from rag_lab.retrieval.dedupe import dedupe_rulebook
from rag_lab.retrieval.qdrant import QdrantBackend
from rag_lab.retrieval.rerank import CrossEncoderReranker


def build_backend(cfg: RAGConfig, dense, bm25, client: QdrantClient | None = None):
    """(backend, note). Qdrant per the config; NumPy if configured so or if Qdrant fails."""
    numpy = NumpyBackend(dense, bm25)
    if cfg.backend != "qdrant":
        return numpy, "numpy (configured)"
    try:
        client = client or QdrantClient(url=cfg.qdrant_url, prefer_grpc=cfg.prefer_grpc, timeout=30)
        return (QdrantBackend(client, cfg, numpy.chunks, numpy._bm25),
                f"qdrant {cfg.qdrant_url} collection {cfg.collection_name}")
    except Exception as e:  # unreachable, missing or incomplete collection
        note = f"numpy (FALLBACK: qdrant unavailable: {type(e).__name__}: {e})"
        print(f"WARNING: {note}", file=sys.stderr)
        return numpy, note


@dataclass
class SearchResult:
    retrieved: list[RetrievedChunk]
    pool: list[int]  # chunk indexes the reranker saw, first-stage order
    timings: dict = field(default_factory=dict)  # embed_s, retrieve_s, rerank_s
    collapsed: list[str] = field(default_factory=list)  # rulebook copies removed by dedupe (v1.3)


class Retriever:
    def __init__(self, cfg: RAGConfig, backend, embedder: Embedder | None = None,
                 reranker: CrossEncoderReranker | None = None):
        self.cfg, self.backend = cfg, backend
        self.embedder = embedder or Embedder(cfg.embed_model)
        model_name = RERANKERS[cfg.reranker]
        self.reranker = reranker or (CrossEncoderReranker(model_name, cfg.rerank_max_length) if model_name else None)

    @property
    def chunks(self) -> list[Chunk]:
        return self.backend.chunks

    def depth(self, k: int) -> int:
        return max(k, self.cfg.rerank_depth) if self.reranker else k

    def first_stage(self, qvec, text: str, n: int, flt: SearchFilter | None = None) -> list[int]:
        b, c = self.backend, self.cfg
        if c.fusion == "server" and isinstance(b, QdrantBackend):
            hits = b.hybrid(qvec, text, n, c.candidates, c.rrf_k, flt)
        else:
            hits = hybrid(b, qvec, text, n, c.candidates, c.rrf_k, flt)
        return [i for i, _ in hits]

    def rank(self, question: str, pool: list[int], k: int) -> list[RetrievedChunk]:
        cands = [RetrievedChunk(rank=r + 1, score=0.0, chunk=self.chunks[i]) for r, i in enumerate(pool)]
        return self.reranker.rerank(question, cands, k) if self.reranker else cands[:k]

    def search(self, question: str, k: int, flt: SearchFilter | None = None, dedupe: bool = False) -> SearchResult:
        t0 = time.perf_counter()
        qvec = self.embedder.embed_query(question, prefix=self.cfg.query_prefix)
        t1 = time.perf_counter()
        pool = self.first_stage(qvec, question, self.depth(k), flt)
        t2 = time.perf_counter()
        collapsed: list[str] = []
        if dedupe:  # rank the whole pool, drop cross-edition rulebook copies, then cut
            retrieved, collapsed = dedupe_rulebook(self.rank(question, pool, len(pool)))
            retrieved = retrieved[:k]
        else:
            retrieved = self.rank(question, pool, k)
        t3 = time.perf_counter()
        return SearchResult(retrieved, pool, {"embed_s": t1 - t0, "retrieve_s": t2 - t1, "rerank_s": t3 - t2}, collapsed)
