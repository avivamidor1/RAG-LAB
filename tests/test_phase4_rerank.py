import tempfile
from pathlib import Path

import numpy as np
import pytest

from rag_lab.core.paths import INDEX_ROOT
from rag_lab.core.types import Chunk, LLMResult, RetrievedChunk
from rag_lab.experiments.phases import apply_overrides, load_pipeline
from rag_lab.experiments.phases.phase3_chunking.bm25 import BM25Index
from rag_lab.experiments.phases.phase3_chunking.config import Phase3Config
from rag_lab.experiments.phases.phase3_chunking.retrieval import DenseIndex, HybridRetriever
from rag_lab.experiments.phases.phase4_rerank.config import Phase4Config
from rag_lab.experiments.phases.phase4_rerank.pipeline import Phase4Pipeline
from rag_lab.experiments.phases.phase4_rerank.query import (QUERY_PROMPT_VERSION, QueryCache, build_queries, cache_key,
                                                parse_lines, transform)
from rag_lab.experiments.phases.phase4_rerank.rerank import CrossEncoderReranker

TEXTS = ["serve toss rules ball", "Rasanter R47 inverted rubber", "blade wood carbon", "rubber sponge hardness"]


def chunk(i, text, header=None):
    return Chunk(chunk_id=f"d{i}#c0", doc_id=f"d{i}", source="reddit", title="t", text=text,
                 char_start=0, char_end=len(text), n_tokens=len(text.split()),
                 metadata={"header": header} if header else {})


# ---------------------------------------------------------------- config

def test_config_reads_phase3_index_and_validates():
    cfg = Phase4Config()
    assert cfg.index_dir == INDEX_ROOT / "phase3_chunking" / Phase3Config().variant
    assert (cfg.query, cfg.reranker) == ("none", "none")  # defaults = Phase 3 behaviour
    assert apply_overrides(cfg, {"reranker": "bge-base", "rerank_depth": "100"}).rerank_depth == 100
    with pytest.raises(ValueError):
        Phase4Config(reranker="nope")
    with pytest.raises(ValueError):
        Phase4Config(query="nope")
    with pytest.raises(ValueError):
        Phase4Config(rerank_depth=3, top_k=5)


# ---------------------------------------------------------------- query transforms

def test_parse_lines_strips_markers_and_duplicates():
    assert parse_lines('1. "first"\n- second\n\n2) First\n• third', 5) == ["first", "second", "third"]
    assert parse_lines("a\nb\nc\nd", 2) == ["a", "b"]


def test_build_queries_per_mode():
    q = "How high is the toss?"
    assert build_queries("none", q, None, 3) == build_queries("hyde", q, "", 3)  # no output -> original
    [h] = build_queries("hyde", q, "The ball shall be projected 16cm.", 3)
    assert h.dense_is_passage and h.dense_text.startswith("The ball") and h.bm25_text == q  # BM25 keeps question
    multi = build_queries("multi", q, "toss height\nHow high is the toss?\nball projection 16 cm", 3)
    assert multi[0].dense_text == q and len(multi) == 3  # original first; the copy of it dropped
    assert build_queries("decompose", q, q, 3)[0].dense_text == q  # one part -> pass through
    parts = build_queries("decompose", q, "2020 thickness rule\n2026 thickness rule", 3)
    assert [p.bm25_text for p in parts] == ["2020 thickness rule", "2026 thickness rule"]


class CountingLLM:
    def __init__(self, text):
        self.text, self.calls = text, []

    def chat(self, messages, model, temperature=0.0, max_tokens=1024, seed=None):
        self.calls.append(messages)
        return LLMResult(self.text, model, 10, 10, 0.001, 0.5)


def test_transform_caches_and_records_original_cost(tmp_path):
    cache, llm = QueryCache(tmp_path / "q.sqlite"), CountingLLM("rewrite one\nrewrite two")
    a = transform("multi", "Q?", llm, "m", n=2, cache=cache)
    b = transform("multi", "Q?", llm, "m", n=2, cache=cache)
    assert len(llm.calls) == 1 and [x.dense_text for x in b.queries] == [x.dense_text for x in a.queries]
    assert b.latency_s == 0.5 and b.cost_usd == 0.001  # cached, but the real cost is still reported
    assert "2 different ways" in llm.calls[0][0]["content"]
    assert transform("none", "Q?", None, "m").queries[0].dense_text == "Q?"  # no LLM needed
    assert cache_key("m", "multi", 2, "Q?") != cache_key("m", "hyde", 2, "Q?")
    assert QUERY_PROMPT_VERSION in str(["m", QUERY_PROMPT_VERSION])


# ---------------------------------------------------------------- reranker

class FakeCrossEncoder:
    """Scores a pair by how many question words appear in the passage."""

    def __init__(self):
        self.pairs = []

    def predict(self, pairs, batch_size=16, show_progress_bar=False):
        self.pairs += pairs
        return [sum(w in p.lower() for w in q.lower().split()) for q, p in pairs]


def test_reranker_reorders_against_the_question_and_sees_headers():
    fake = FakeCrossEncoder()
    rr = CrossEncoderReranker("fake", model=fake)
    cands = [RetrievedChunk(1, 0.9, chunk(0, "nothing relevant")),
             RetrievedChunk(2, 0.8, chunk(1, "037 MX-K In", header="LARC 2018B › TIBHAR")),
             RetrievedChunk(3, 0.7, chunk(2, "also nothing"))]
    out = rr.rerank("tibhar mx-k code", cands, k=2)
    assert [r.chunk.chunk_id for r in out] == ["d1#c0", "d0#c0"]  # tie 0-0 keeps first-stage order
    assert [r.rank for r in out] == [1, 2]
    assert fake.pairs[1] == ("tibhar mx-k code", "LARC 2018B › TIBHAR\n\n037 MX-K In")


# ---------------------------------------------------------------- pipeline

class FakeEmbedder:
    """Query text -> one-hot on the TEXTS entry sharing the most words (enough to steer dense search)."""

    def embed_query(self, text, prefix=""):
        v = np.zeros(len(TEXTS), np.float32)
        overlap = [len(set(text.lower().split()) & set(t.lower().split())) for t in TEXTS]
        v[int(np.argmax(overlap))] = 1
        return v


@pytest.fixture
def index():
    chunks = [chunk(i, t) for i, t in enumerate(TEXTS)]
    return DenseIndex(np.eye(len(TEXTS), dtype=np.float32), chunks), BM25Index.build(TEXTS, analyzer="simple"), {}


def make(index, llm=None, reranker=None, **cfg):
    return Phase4Pipeline(Phase4Config(candidates=4, rerank_depth=4, top_k=2, **cfg), llm=llm, index=index,
                          embedder=FakeEmbedder(), reranker=reranker,
                          query_cache=QueryCache(Path(tempfile.mkdtemp()) / "q.sqlite"))  # never the real cache


def test_no_transform_no_rerank_is_exactly_phase3(index):
    dense, bm25, _ = index
    p3 = HybridRetriever(dense, bm25, candidates=4)
    q = "rubber hardness"
    got = make(index).retrieve(q, 3)
    want = p3.search(FakeEmbedder().embed_query(q), q, 3)
    assert [(r.chunk.chunk_id, r.score) for r in got] == [(r.chunk.chunk_id, r.score) for r in want]


def test_multi_query_fuses_all_queries(index):
    llm = CountingLLM("carbon blade wood")  # the rewrite finds a chunk the question never would
    p = make(index, llm=llm, query="multi")
    ids = [r.chunk.chunk_id for r in p.retrieve("serve toss", 4)]
    assert "d0#c0" in ids[:2] and "d2#c0" in ids[:2]
    assert p.last_timing["n_queries"] == 2 and p.last_timing["llm_output"] == "carbon blade wood"


def test_rerank_stage_runs_on_the_original_question(index):
    fake = FakeCrossEncoder()
    llm = CountingLLM("blade wood carbon")
    p = make(index, llm=llm, reranker=CrossEncoderReranker("fake", model=fake), query="hyde")
    out = p.retrieve("sponge hardness", 2)
    assert {q for q, _ in fake.pairs} == {"sponge hardness"}  # never the HyDE passage
    assert out[0].chunk.chunk_id == "d3#c0" and len(out) == 2 and p.last_timing["rerank_s"] >= 0


def test_registered_phase_builds_from_overrides():
    from rag_lab.experiments.phases import PHASES
    assert "phase4_rerank" in PHASES
    with pytest.raises(SystemExit):
        load_pipeline("phase4_rerank", {"no_such_knob": "1"})
