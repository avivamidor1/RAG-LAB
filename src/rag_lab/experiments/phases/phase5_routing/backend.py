"""The search interface every later phase talks to, and its in-memory implementation.

A `SearchBackend` answers three questions, each optionally restricted by a metadata filter:
  dense(vec, k, filter)   nearest chunks by embedding
  sparse(text, k, filter) best chunks by BM25
  fetch(filter, limit)    every chunk matching a filter, in index order (no scoring)

`NumpyBackend` implements it over Phase 3's arrays: a filter is a boolean mask. With no filter
it calls exactly Phase 3's code, so results are identical. Phase 6 adds a Qdrant backend behind
the same interface (payload filters instead of masks).

`hybrid()` is Phase 2's RRF fusion (top `candidates` from each retriever) written against the
interface instead of the arrays.
"""

from dataclasses import asdict, dataclass
from typing import Protocol

import numpy as np

from rag_lab.core.types import Chunk
from rag_lab.experiments.phases.phase3_chunking.bm25 import BM25Index
from rag_lab.experiments.phases.phase3_chunking.fusion import rrf
from rag_lab.experiments.phases.phase3_chunking.retrieval import DenseIndex


@dataclass(frozen=True)
class SearchFilter:
    """Empty fields mean "no restriction". `editions` only restricts chunks that have an edition
    (rulebook, LARC): a filter can't accidentally remove Wikipedia or Reddit chunks by edition."""
    sources: tuple[str, ...] = ()
    editions: tuple[str, ...] = ()
    groups: tuple[str, ...] = ()  # LARC supplier groups, exact metadata values
    kinds: tuple[str, ...] = ()  # chunk kinds: section, larc_row, window, wikipedia, front_page

    def __bool__(self) -> bool:
        return bool(self.sources or self.editions or self.groups or self.kinds)

    def to_dict(self) -> dict:
        return {k: list(v) for k, v in asdict(self).items() if v}


class SearchBackend(Protocol):
    chunks: list[Chunk]

    def dense(self, query_vec: np.ndarray, k: int, flt: SearchFilter | None = None) -> list[tuple[int, float]]: ...

    def sparse(self, text: str, k: int, flt: SearchFilter | None = None) -> list[tuple[int, float]]: ...

    def fetch(self, flt: SearchFilter, limit: int) -> list[int]: ...


def _top(scores: np.ndarray, candidates: np.ndarray, k: int) -> list[tuple[int, float]]:
    """Best k of `candidates` by score, ties in index order (same as Phase 2's argpartition + stable sort)."""
    if k <= 0 or len(candidates) == 0:
        return []
    k = min(k, len(candidates))
    s = scores[candidates]
    top = np.argpartition(-s, k - 1)[:k]
    top = top[np.argsort(-s[top], kind="stable")]
    return [(int(candidates[i]), float(s[i])) for i in top]


class NumpyBackend:
    def __init__(self, dense: DenseIndex, bm25: BM25Index):
        if bm25.n_docs != len(dense.chunks):
            raise ValueError("dense and BM25 indexes must be built from the same chunks")
        self._dense, self._bm25 = dense, bm25
        self.chunks = dense.chunks
        meta = [c.metadata for c in self.chunks]
        self._col = {
            "source": np.array([c.source for c in self.chunks]),
            "edition": np.array([str(m.get("edition") or "") for m in meta]),
            "group": np.array([str(m.get("group") or "") for m in meta]),
            "kind": np.array([str(m.get("kind") or "") for m in meta]),
        }
        self._masks: dict[SearchFilter, np.ndarray] = {}

    def mask(self, flt: SearchFilter | None) -> np.ndarray | None:
        if not flt:
            return None
        if flt not in self._masks:
            m = np.ones(len(self.chunks), dtype=bool)
            if flt.sources:
                m &= np.isin(self._col["source"], flt.sources)
            if flt.editions:
                m &= (self._col["edition"] == "") | np.isin(self._col["edition"], flt.editions)
            if flt.groups:
                m &= np.isin(self._col["group"], flt.groups)
            if flt.kinds:
                m &= np.isin(self._col["kind"], flt.kinds)
            self._masks[flt] = m
        return self._masks[flt]

    def dense(self, query_vec, k, flt=None):
        m = self.mask(flt)
        if m is None:
            return self._dense.top(query_vec, k)  # Phase 3's exact code path
        scores = self._dense.embeddings @ query_vec.astype(np.float32)
        return _top(scores, np.flatnonzero(m), k)

    def sparse(self, text, k, flt=None):
        m = self.mask(flt)
        if m is None:
            return self._bm25.search(text, k)
        scores = self._bm25.scores(text)
        return _top(scores, np.flatnonzero(m & (scores > 0)), k)  # no shared term -> never returned

    def fetch(self, flt, limit):
        m = self.mask(flt)
        idx = np.arange(len(self.chunks)) if m is None else np.flatnonzero(m)
        return [int(i) for i in idx[:limit]]


def hybrid(backend: SearchBackend, query_vec, text: str, n: int, candidates: int = 50, rrf_k: int = 60,
           flt: SearchFilter | None = None) -> list[tuple[int, float]]:
    """Phase 2's hybrid RRF: top max(n, candidates) from each retriever, fused, top n."""
    m = max(n, candidates)
    dense_hits = backend.dense(query_vec, m, flt)
    sparse_hits = backend.sparse(text, m, flt)
    return rrf([[i for i, _ in dense_hits], [i for i, _ in sparse_hits]], k=rrf_k)[:n]
