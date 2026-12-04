"""Phase 2 retrieval: Phase 1's exact dense search, BM25, and their fusion.

DenseIndex is Phase 1's, plus `top()` returning (index, score) pairs for fusion.
HybridRetriever takes the top `candidates` from each retriever, fuses them, and
returns the top k. A chunk only one retriever found can still win.
"""

import numpy as np

from rag_lab.core.types import Chunk, RetrievedChunk
from rag_lab.experiments.phases.phase3_chunking.bm25 import BM25Index
from rag_lab.experiments.phases.phase3_chunking.fusion import rrf, weighted

MODES = ("dense", "bm25", "hybrid_rrf", "hybrid_weighted")


class DenseIndex:
    def __init__(self, embeddings: np.ndarray, chunks: list[Chunk]):
        if len(embeddings) != len(chunks):
            raise ValueError(f"{len(embeddings)} vectors but {len(chunks)} chunks")
        self.embeddings = embeddings.astype(np.float32, copy=False)
        self.chunks = chunks

    def top(self, query_vec: np.ndarray, k: int) -> list[tuple[int, float]]:
        if len(self.chunks) == 0 or k <= 0:
            return []
        scores = self.embeddings @ query_vec.astype(np.float32)
        k = min(k, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]  # unordered top k, O(n)
        top = top[np.argsort(-scores[top], kind="stable")]  # order just those k
        return [(int(i), float(scores[i])) for i in top]

    def search(self, query_vec: np.ndarray, k: int) -> list[RetrievedChunk]:
        return [RetrievedChunk(rank=r + 1, score=s, chunk=self.chunks[i])
                for r, (i, s) in enumerate(self.top(query_vec, k))]


class HybridRetriever:
    def __init__(self, dense: DenseIndex, bm25: BM25Index, mode: str = "hybrid_rrf",
                 candidates: int = 50, rrf_k: int = 60, dense_weight: float = 0.5):
        if mode not in MODES:
            raise ValueError(f"unknown retrieval mode {mode!r}; one of {MODES}")
        if bm25.n_docs != len(dense.chunks):
            raise ValueError(f"BM25 index has {bm25.n_docs} chunks, dense index {len(dense.chunks)}: "
                             "they must be built from the same chunks.jsonl")
        self.dense, self.bm25, self.mode = dense, bm25, mode
        self.candidates, self.rrf_k, self.dense_weight = candidates, rrf_k, dense_weight

    def retrieve(self, query_vec: np.ndarray | None, query_text: str, k: int) -> list[tuple[int, float]]:
        """Top-k (chunk index, score), best first. query_vec may be None in bm25 mode."""
        n = max(k, self.candidates)
        if self.mode == "dense":
            return self.dense.top(query_vec, k)
        if self.mode == "bm25":
            return self.bm25.search(query_text, k)
        dense_hits = self.dense.top(query_vec, n)
        bm25_hits = self.bm25.search(query_text, n)
        if self.mode == "hybrid_rrf":
            fused = rrf([[i for i, _ in dense_hits], [i for i, _ in bm25_hits]], k=self.rrf_k)
        else:
            fused = weighted([dict(dense_hits), dict(bm25_hits)], [self.dense_weight, 1 - self.dense_weight])
        return fused[:k]

    def search(self, query_vec: np.ndarray | None, query_text: str, k: int) -> list[RetrievedChunk]:
        return [RetrievedChunk(rank=r + 1, score=float(s), chunk=self.dense.chunks[i])
                for r, (i, s) in enumerate(self.retrieve(query_vec, query_text, k))]
