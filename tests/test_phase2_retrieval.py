import numpy as np
import pytest

from rag_lab.core.types import Chunk
from rag_lab.experiments.phases import apply_overrides
from rag_lab.experiments.phases.phase2_hybrid.bm25 import BM25Index
from rag_lab.experiments.phases.phase2_hybrid.config import Phase2Config
from rag_lab.experiments.phases.phase2_hybrid.retrieval import DenseIndex, HybridRetriever

TEXTS = ["serve toss rules ball", "Rasanter R47 inverted rubber", "blade wood carbon", "rubber sponge hardness"]


def chunk(i, text):
    return Chunk(chunk_id=f"d{i}#c0", doc_id=f"d{i}", source="reddit", title="t", text=text,
                 char_start=0, char_end=len(text), n_tokens=len(text.split()))


@pytest.fixture
def parts():
    chunks = [chunk(i, t) for i, t in enumerate(TEXTS)]
    emb = np.eye(4, dtype=np.float32)  # chunk i points along axis i
    return DenseIndex(emb, chunks), BM25Index.build(TEXTS, analyzer="codes")


def qvec(i):
    v = np.zeros(4, dtype=np.float32)
    v[i] = 1
    return v


def test_dense_mode_is_phase1_dense_search(parts):
    dense, bm25 = parts
    r = HybridRetriever(dense, bm25, mode="dense").search(qvec(2), "anything", 2)
    assert [x.chunk.chunk_id for x in r] == [x.chunk.chunk_id for x in dense.search(qvec(2), 2)]


def test_bm25_mode_finds_the_exact_code_without_a_vector(parts):
    dense, bm25 = parts
    r = HybridRetriever(dense, bm25, mode="bm25").search(None, "R47", 2)
    assert r[0].chunk.chunk_id == "d1#c0" and r[0].rank == 1


@pytest.mark.parametrize("mode", ["hybrid_rrf", "hybrid_weighted"])
def test_hybrid_surfaces_what_either_retriever_found(parts, mode):
    dense, bm25 = parts
    # dense points at chunk 2 (blade); the text names R47 (chunk 1)
    r = HybridRetriever(dense, bm25, mode=mode, candidates=1).search(qvec(2), "R47", 2)
    assert {x.chunk.chunk_id for x in r} == {"d1#c0", "d2#c0"}
    assert [x.rank for x in r] == [1, 2]


def test_mismatched_indexes_are_rejected(parts):
    dense, _ = parts
    with pytest.raises(ValueError):
        HybridRetriever(dense, BM25Index.build(TEXTS[:3]), mode="hybrid_rrf")


def test_unknown_mode_is_rejected(parts):
    with pytest.raises(ValueError):
        HybridRetriever(*parts, mode="magic")


def test_overrides_are_typed():
    cfg = apply_overrides(Phase2Config(), {"rrf_k": "30", "dense_weight": "0.7", "retrieval": "bm25"})
    assert (cfg.rrf_k, cfg.dense_weight, cfg.retrieval) == (30, 0.7, "bm25")


def test_unknown_override_is_an_error():
    with pytest.raises(SystemExit):
        apply_overrides(Phase2Config(), {"rrf": "30"})
