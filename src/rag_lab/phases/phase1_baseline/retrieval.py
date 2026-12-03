"""Phase 1 retrieval: exact cosine similarity over a numpy matrix.

Embeddings are L2-normalised, so cosine similarity is a plain dot product, and
scoring every chunk is one matrix-vector multiply (~72k x 384: a few ms).
No approximate index (HNSW/IVF), so retrieval misses here come from the
embeddings, never from the search structure. Phase 6 measures that difference.
"""

import numpy as np

from rag_lab.common.types import Chunk, RetrievedChunk


class DenseIndex:
    def __init__(self, embeddings: np.ndarray, chunks: list[Chunk]):
        if len(embeddings) != len(chunks):
            raise ValueError(f"{len(embeddings)} vectors but {len(chunks)} chunks")
        self.embeddings = embeddings.astype(np.float32, copy=False)
        self.chunks = chunks

    def search(self, query_vec: np.ndarray, k: int) -> list[RetrievedChunk]:
        if len(self.chunks) == 0 or k <= 0:
            return []
        scores = self.embeddings @ query_vec.astype(np.float32)
        k = min(k, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]  # unordered top k, O(n)
        top = top[np.argsort(-scores[top], kind="stable")]  # order just those k
        return [RetrievedChunk(rank=r + 1, score=float(scores[i]), chunk=self.chunks[i])
                for r, i in enumerate(top)]
