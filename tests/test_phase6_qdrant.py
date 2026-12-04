"""Phase 6 against Phase 5, with no Docker: qdrant-client's in-memory local mode searches exactly,
so the Qdrant backend must return what the NumPy backend returns on the tiny corpus."""

import numpy as np
import pytest
from qdrant_client import QdrantClient, models

from rag_lab.experiments.phases import load_pipeline
from rag_lab.experiments.phases.phase4_rerank.rerank import CrossEncoderReranker
from rag_lab.experiments.phases.phase5_routing.backend import NumpyBackend, SearchFilter, hybrid
from rag_lab.experiments.phases.phase6_qdrant import indexer
from rag_lab.experiments.phases.phase6_qdrant.backend import QdrantBackend, to_qdrant_filter
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config
from rag_lab.experiments.phases.phase6_qdrant.pipeline import Phase6Pipeline
from rag_lab.experiments.phases.phase3_chunking.bm25 import BM25Index
from rag_lab.experiments.phases.phase3_chunking.retrieval import DenseIndex
from tests.test_phase5_routing import FakeCrossEncoder, FakeEmbedder, make, make_chunks

QUERIES = ["service toss height", "tuttle spring rubber", "Ma Long Olympic", "mx-k tibhar code", "dragon in dhs",
           "zzz unknown words"]
FILTERS = [None, SearchFilter(sources=("rulebook",)), SearchFilter(sources=("rulebook",), editions=("2026",)),
           SearchFilter(sources=("larc",), editions=("2017A",), groups=("TUTTLE (supplier 9)",), kinds=("larc_row",)),
           SearchFilter(editions=("2018B",)), SearchFilter(kinds=("window", "wikipedia"))]


def qdrant(index, **cfg):
    """Defaults to the Q0 parity configuration (baked BM25, client fusion) unless overridden."""
    client = QdrantClient(":memory:")
    c = Phase6Config(**{"bm25": "baked", "fusion": "client", **cfg})
    indexer.build(c, client=client, index=index, quiet=True)
    dense, bm25, _ = index
    return client, QdrantBackend(client, c, dense.chunks, bm25), NumpyBackend(dense, bm25)


@pytest.fixture
def index():
    """Phase 5's tiny corpus, with a little fixed noise on the chunk vectors so dense scores never tie
    exactly (ties are ordered differently by NumPy and Qdrant; the real corpus measures that in Q0)."""
    chunks, emb = make_chunks(), FakeEmbedder()
    rng = np.random.default_rng(0)
    vecs = np.stack([emb.vec(c.text) for c in chunks]) + rng.normal(0, 0.05, (len(chunks), len(emb.vocab)))
    vecs = (vecs / np.linalg.norm(vecs, axis=1, keepdims=True)).astype(np.float32)
    return DenseIndex(vecs, chunks), BM25Index.build([c.text for c in chunks], analyzer="simple"), {}


pytestmark = pytest.mark.filterwarnings("ignore:.*(Local mode|local Qdrant).*:UserWarning")


def rounded(hits):
    return [(i, round(s, 4)) for i, s in hits]


def same_up_to_ties(a, b) -> bool:
    """Same score sequence, and the same ids at each score: equal scores may come back in any order
    (NumPy: stable argsort by index; Qdrant: its own order). Callers ask for k >= every match."""
    by_score = lambda hits: {round(s, 4): sorted(i for i, t in hits if round(t, 4) == round(s, 4)) for _, s in hits}
    return [round(s, 4) for _, s in a] == [round(s, 4) for _, s in b] and by_score(a) == by_score(b)


def test_config_defaults_are_the_adopted_c1():
    c = Phase6Config()
    assert (c.backend, c.search, c.fusion, c.quantization, c.bm25) == ("qdrant", "exact", "server", "none", "idf_modifier")
    assert c.collection_name == "rag_lab_p3_idf"
    assert Phase6Config(bm25="baked").collection_name == "rag_lab_p3"
    assert Phase6Config(backend="numpy").fusion == "server"  # ignored on NumPy: client rrf() is equivalent
    assert Phase6Config(bm25="idf_modifier", quantization="int8").collection_name == "rag_lab_p3_idf_int8"
    assert c.index_dir.parent.name == "phase3_chunking"  # same index as Phases 3-5
    with pytest.raises(ValueError):
        Phase6Config(backend="numpy", search="hnsw")
    with pytest.raises(ValueError):
        Phase6Config(fusion="both")


def test_filter_translation():
    assert to_qdrant_filter(None) is None and to_qdrant_filter(SearchFilter()) is None
    f = to_qdrant_filter(SearchFilter(sources=("larc",), editions=("2017A",)))
    conds = {c.key: c.match.any for c in f.must}
    assert conds == {"source": ["larc"], "edition": ["2017A", ""]}  # "" keeps chunks with no edition


def test_dense_sparse_and_fetch_match_numpy_for_every_filter(index):
    _, qb, nb = qdrant(index)
    emb = FakeEmbedder()
    for q in QUERIES:
        for flt in FILTERS:
            assert same_up_to_ties(qb.dense(emb.vec(q), 10, flt), nb.dense(emb.vec(q), 10, flt)), (q, flt)
            assert same_up_to_ties(qb.sparse(q, 10, flt), nb.sparse(q, 10, flt)), (q, flt)
    for flt in FILTERS[1:]:
        assert qb.fetch(flt, 100) == nb.fetch(flt, 100)
    assert qb.fetch(FILTERS[3], 2) == nb.fetch(FILTERS[3], 2) == [2, 3]


def test_client_fusion_matches_phase5_hybrid(index):
    _, qb, nb = qdrant(index)
    emb = FakeEmbedder()
    for q in QUERIES[:5]:  # the last has an all-zero query vector: every dense score ties
        for flt in FILTERS:
            a = hybrid(qb, emb.vec(q), q, 10, candidates=10, flt=flt)
            b = hybrid(nb, emb.vec(q), q, 10, candidates=10, flt=flt)
            assert same_up_to_ties(a, b), (q, flt)


def test_server_fusion_has_the_same_rrf_scores(index):
    """Qdrant's RRF gives the same scores as our rrf() once its 0-based ranks are accounted for (k + 1)."""
    _, qb, nb = qdrant(index)
    emb = FakeEmbedder()
    for q in QUERIES[:5]:
        server = qb.hybrid(emb.vec(q), q, 10, candidates=10, rrf_k=60)
        client = hybrid(nb, emb.vec(q), q, 10, candidates=10, rrf_k=60)
        assert same_up_to_ties(server, client), q


def test_idf_modifier_reproduces_baked_bm25(index):
    _, qb, _ = qdrant(index)
    _, qi, _ = qdrant(index, bm25="idf_modifier")
    for q in QUERIES:
        assert [(i, round(s, 3)) for i, s in qi.sparse(q, 10)] == [(i, round(s, 3)) for i, s in qb.sparse(q, 10)], q


def test_indexer_is_idempotent_and_detects_a_complete_collection(index):
    client, _, _ = qdrant(index)
    cfg = Phase6Config(bm25="baked")
    assert indexer.build(cfg, client=client, index=index, quiet=True)["skipped"] is True
    indexer.build(cfg, client=client, index=index, recreate=True, quiet=True)
    assert client.count(cfg.collection_name, exact=True).count == len(index[0].chunks)
    client.delete(cfg.collection_name, points_selector=models.PointIdsList(points=[0]), wait=True)
    assert not indexer.is_complete(client, cfg.collection_name, index[0].chunks)
    p = client.retrieve(cfg.collection_name, [3], with_payload=True)[0].payload
    assert p["chunk"]["chunk_id"] == "d3#c0" and (p["source"], p["edition"], p["kind"]) == ("larc", "2017A", "larc_row")
    assert p["group"] == "TUTTLE (supplier 9)"


def make6(index, client, **cfg):
    defaults = dict(candidates=10, rerank_depth=10, top_k=3)
    return Phase6Pipeline(Phase6Config(**{**defaults, **cfg}), qdrant_client=client, index=index,
                          embedder=FakeEmbedder(), reranker=CrossEncoderReranker("fake", model=FakeCrossEncoder()),
                          query_cache=None, route_cache=None)


@pytest.mark.parametrize("fusion,bm25", [("client", "baked"), ("server", "baked"), ("server", "idf_modifier")])
def test_pipeline_on_qdrant_is_exactly_phase5_r1(index, fusion, bm25):
    client, _, _ = qdrant(index, bm25=bm25)
    p5, p6 = make(index), make6(index, client, fusion=fusion, bm25=bm25)
    assert isinstance(p6.backend, QdrantBackend) and p6.describe()["backend"] == "QdrantBackend"
    for q in QUERIES[:5]:
        a, b = p5.retrieve(q, 10), p6.retrieve(q, 10)  # whole corpus: the fake reranker ties a lot
        pairs = lambda rs: [(int(r.chunk.chunk_id[1:-3]), r.score) for r in rs]
        assert same_up_to_ties(pairs(a), pairs(b)), q


def test_pipeline_falls_back_to_numpy_without_the_collection(index, capsys):
    p6 = make6(index, QdrantClient(":memory:"))  # empty: no collection
    assert isinstance(p6.backend, NumpyBackend)
    assert "FALLBACK" in p6.describe()["backend_note"] and "FALLBACK" in capsys.readouterr().err
    assert len(p6.retrieve("service toss height", 3)) == 3


def test_registered():
    assert "phase6_qdrant" in __import__("rag_lab.experiments.phases", fromlist=["PHASES"]).PHASES
    assert load_pipeline.__name__ == "load_pipeline"


def test_sparse_rows_divide_idf_back_out(index):
    _, bm25, _ = index
    baked, tf = indexer.sparse_rows(bm25, "baked"), indexer.sparse_rows(bm25, "idf_modifier")
    np.testing.assert_allclose(tf.multiply(indexer.idf(bm25)[None, :]).toarray(), baked.toarray(), rtol=1e-5)
