import numpy as np
import pytest

from rag_lab.core.types import Chunk, LLMResult
from rag_lab.experiments.phases import load_pipeline
from rag_lab.experiments.phases.phase3_chunking.bm25 import BM25Index
from rag_lab.experiments.phases.phase3_chunking.retrieval import DenseIndex, HybridRetriever
from rag_lab.experiments.phases.phase4_rerank.config import Phase4Config
from rag_lab.experiments.phases.phase4_rerank.pipeline import Phase4Pipeline
from rag_lab.experiments.phases.phase4_rerank.rerank import CrossEncoderReranker
from rag_lab.experiments.phases.phase5_routing.backend import NumpyBackend, SearchFilter, hybrid
from rag_lab.experiments.phases.phase5_routing.config import Phase5Config
from rag_lab.experiments.phases.phase5_routing.graph import ABSTAIN_TEXT, EvidenceGrade, route_filter
from rag_lab.experiments.phases.phase5_routing.pipeline import Phase5Pipeline
from rag_lab.experiments.phases.phase5_routing.router import LLMRoute, Router, Vocab, rules_route, supplier_names
from rag_lab.experiments.phases.phase5_routing.tracing import NOOP, Tracer

# (source, text, metadata): a tiny corpus with every kind of chunk Phase 5 filters on
DOCS = [
    ("rulebook", "service toss ball projected 16cm", {"edition": "2025", "kind": "section"}),
    ("rulebook", "service toss ball projected 16cm near vertically", {"edition": "2026", "kind": "section"}),
    ("larc", "001 Spring In", {"edition": "2017A", "kind": "larc_row", "group": "TUTTLE (supplier 9)"}),
    ("larc", "002 Summer Out", {"edition": "2017A", "kind": "larc_row", "group": "TUTTLE (supplier 9)"}),
    ("larc", "003 Autumn Long", {"edition": "2017A", "kind": "larc_row", "group": "TUTTLE (supplier 9)"}),
    ("larc", "037 MX-K In", {"edition": "2018B", "kind": "larc_row", "group": "TIBHAR (supplier 12)"}),
    ("larc", "001 Dragon In", {"edition": "2018B", "kind": "larc_row", "group": "DOUBLE HAPPINESS / DHS (supplier 24)"}),
    ("wikipedia", "Ma Long won the 2016 Olympic singles", {"kind": "wikipedia"}),
    ("reddit", "my service toss is too low, any tips for spin", {"kind": "window"}),
    ("reddit", "Tuttle rubbers are cheap and spring is grippy", {"kind": "window"}),
]


def make_chunks():
    return [Chunk(chunk_id=f"d{i}#c0", doc_id=f"{s}:{i}", source=s, title="t", text=t, char_start=0,
                  char_end=len(t), n_tokens=len(t.split()), metadata=m) for i, (s, t, m) in enumerate(DOCS)]


class FakeEmbedder:
    """Bag-of-words vector over the corpus vocabulary: enough to make dense search meaningful."""

    def __init__(self):
        self.vocab = sorted({w for _, t, _ in DOCS for w in t.lower().split()})

    def vec(self, text):
        v = np.array([text.lower().split().count(w) for w in self.vocab], np.float32)
        return v / (np.linalg.norm(v) or 1)

    def embed_query(self, text, prefix=""):
        return self.vec(text)


@pytest.fixture
def index():
    chunks = make_chunks()
    emb = FakeEmbedder()
    dense = DenseIndex(np.stack([emb.vec(c.text) for c in chunks]), chunks)
    return dense, BM25Index.build([c.text for c in chunks], analyzer="simple"), {}


class FakeCrossEncoder:
    def predict(self, pairs, batch_size=16, show_progress_bar=False):
        return [sum(w in p.lower() for w in q.lower().split()) for q, p in pairs]


class ScriptedLLM:
    """parse() returns the next scripted object for its schema; chat() a fixed answer."""

    def __init__(self, routes=(), grades=()):
        self.routes, self.grades, self.calls = list(routes), list(grades), []

    def parse(self, messages, model, schema, temperature=0.0, max_tokens=100):
        self.calls.append(schema.__name__)
        obj = (self.routes if schema is LLMRoute else self.grades).pop(0)
        return obj, LLMResult(obj.model_dump_json(), model, 100, 10, 0.001, 0.2)

    def chat(self, messages, model, temperature=0.0, max_tokens=800, seed=None):
        self.calls.append("chat")
        if "different ways" in messages[0]["content"]:  # Phase 4 multi-query rewrite
            return LLMResult("ball toss height\nservice toss rule", model, 50, 10, 0.0005, 0.3)
        return LLMResult("answer [S1]", model, 500, 20, 0.002, 0.5)


def make(index, llm=None, tracer=None, **cfg):
    defaults = dict(candidates=10, rerank_depth=10, top_k=3)
    return Phase5Pipeline(Phase5Config(**{**defaults, **cfg}), llm=llm, index=index, embedder=FakeEmbedder(),
                          reranker=CrossEncoderReranker("fake", model=FakeCrossEncoder()),
                          query_cache=None, route_cache=None, tracer=tracer)


def ids(rs):
    return [r.chunk.chunk_id for r in rs]


# ---------------------------------------------------------------- config

def test_config_defaults_are_r1_and_validate():
    cfg = Phase5Config()
    assert (cfg.reranker, cfg.router, cfg.filter_mode, cfg.grader) == ("minilm", "none", "none", "none")
    for bad in (dict(router="x"), dict(filter_mode="hard"), dict(rewrite="rulebook"), dict(query="hyde"),
                dict(router="oracle", oracle_questions="eval/holdout/questions_test.jsonl")):
        with pytest.raises(ValueError):
            Phase5Config(**bad)


# ---------------------------------------------------------------- backend

def test_backend_without_filter_is_phase3_and_filters_mask(index):
    dense, bm25, _ = index
    b, q = NumpyBackend(dense, bm25), FakeEmbedder().vec("service toss")
    assert b.dense(q, 5) == dense.top(q, 5) and b.sparse("service toss", 5) == bm25.search("service toss", 5)
    only_reddit = SearchFilter(sources=("reddit",))
    assert {b.chunks[i].source for i, _ in b.dense(q, 5, only_reddit)} == {"reddit"}
    assert [i for i, _ in b.sparse("service toss", 5, only_reddit)] == [8]  # no shared term -> not returned
    # editions restrict only chunks that have one: 2026 rulebook + all non-editioned chunks survive
    m = b.mask(SearchFilter(editions=("2026",)))
    assert not m[0] and m[1] and m[7] and m[8]
    tuttle = SearchFilter(groups=("TUTTLE (supplier 9)",), kinds=("larc_row",))
    assert b.fetch(tuttle, 10) == [2, 3, 4] and b.fetch(tuttle, 2) == [2, 3]


def test_hybrid_matches_phase3_retriever(index):
    dense, bm25, _ = index
    q = "tuttle spring rubber"
    vec = FakeEmbedder().vec(q)
    want = HybridRetriever(dense, bm25, candidates=10).retrieve(vec, q, 6)
    assert hybrid(NumpyBackend(dense, bm25), vec, q, 6, candidates=10) == want


# ---------------------------------------------------------------- router

def test_vocab_and_rules(index):
    vocab = Vocab.from_chunks(make_chunks())
    assert supplier_names("DOUBLE HAPPINESS / DHS (supplier 24)") == ["double happiness", "dhs"]
    assert vocab.editions["larc"] == {"2017A", "2018B"} and vocab.groups_for("DHS") == ("DOUBLE HAPPINESS / DHS (supplier 24)",)
    r = rules_route("Which Tuttle rubbers are in LARC 2017A?", vocab)
    assert (r.source, r.editions, r.supplier, r.groups) == ("larc", ("2017A",), "tuttle", ("TUTTLE (supplier 9)",))
    r = rules_route("What did the ITTF Handbook 2026 change about the toss vs 2025?", vocab)
    assert (r.source, r.editions) == ("rulebook", ("2025", "2026"))
    assert rules_route("In 2017 a rule changed for players", vocab).source is None  # "2017 a" is not 2017A
    assert rules_route("What does reddit think of Tuttle?", vocab).source == "reddit"
    assert rules_route("Who won the 2016 Olympics?", vocab).source is None  # no cue: unrouted


def test_llm_router_checks_editions_against_the_index_and_falls_back(index):
    vocab = Vocab.from_chunks(make_chunks())
    llm = ScriptedLLM(routes=[LLMRoute(source="larc", editions=["2018B", "2019A"], supplier="Tibhar")])
    r = Router("llm", vocab, lambda: llm).route("Is MX-K approved?")
    assert (r.source, r.editions, r.groups, r.by) == ("larc", ("2018B",), ("TIBHAR (supplier 12)",), "llm")
    assert r.cost_usd == 0.001  # 2019A isn't in the index: dropped, not searched for
    cued = Router("llm", vocab, lambda: ScriptedLLM()).route("Which Tuttle rubbers are in LARC 2017A?")
    assert (cued.source, cued.by) == ("larc", "rules")  # rules fired: the LLM is never called
    broken = Router("llm", vocab, lambda: ScriptedLLM()).route("Is the Tuttle Spring rubber approved?")
    assert broken.source is None and broken.by.startswith("rules (llm failed")


def test_oracle_router_reads_gold_sources(tmp_path):
    f = tmp_path / "q.jsonl"
    f.write_text('{"question": "Q1", "sources": ["rulebook:2025", "rulebook:2026"]}\n'
                 '{"question": "Q2", "sources": ["wikipedia:1", "reddit:2"]}\n')
    r = Router("oracle", Vocab({}, {}), oracle_questions=f)
    assert (r.route("Q1").source, r.route("Q1").editions) == ("rulebook", ("2025", "2026"))
    assert r.route("Q2").source == "multi" and r.route("unknown").source is None
    assert not route_filter(r.route("Q2").to_dict())  # multi: no filter


# ---------------------------------------------------------------- the graph

def test_everything_off_is_exactly_phase4_r1(index):
    p4 = Phase4Pipeline(Phase4Config(candidates=10, rerank_depth=10, top_k=3, reranker="minilm"), index=index,
                        embedder=FakeEmbedder(), reranker=CrossEncoderReranker("fake", model=FakeCrossEncoder()),
                        query_cache=None)
    p5 = make(index)
    for q in ("service toss height", "tuttle spring rubber", "Ma Long Olympic", "mx-k tibhar code"):
        a, b = p4.retrieve(q, 5), p5.retrieve(q, 5)
        assert [(r.chunk.chunk_id, r.score) for r in a] == [(r.chunk.chunk_id, r.score) for r in b]
    assert p5.last_timing["route"] is None and p5.last_timing["pool_size"] == 10


def test_hard_filter_restricts_and_union_keeps_unfiltered(index):
    route = LLMRoute(source="rulebook", editions=["2026"], supplier=None)
    hard = make(index, llm=ScriptedLLM(routes=[route]), router="llm", filter_mode="hard")
    got = hard.retrieve("how high is the service toss", 3)
    assert ids(got) == ["d1#c0"]  # only the 2026 rulebook section can match
    assert hard.last_timing["filter"] == {"sources": ["rulebook"], "editions": ["2026"]}
    union = make(index, llm=ScriptedLLM(routes=[route]), router="llm", filter_mode="union")
    got = union.retrieve("how high is the service toss", 3)
    assert "d8#c0" in ids(got)  # the Reddit toss thread is still a candidate


def test_rewrite_runs_only_for_rulebook_routes(index):
    llm = ScriptedLLM(routes=[LLMRoute(source="reddit", editions=[], supplier=None),
                              LLMRoute(source="rulebook", editions=[], supplier=None)])
    p = make(index, llm=llm, router="llm", rewrite="rulebook")
    p.retrieve("toss tips", 3)
    assert "chat" not in llm.calls and p.last_timing["n_queries"] == 1
    p.retrieve("toss rule", 3)
    assert llm.calls.count("chat") == 1 and p.last_timing["n_queries"] == 3  # question + 2 rewrites


def test_structured_fetch_adds_supplier_rows_with_a_cap(index):
    route = LLMRoute(source="larc", editions=["2017A"], supplier="Tuttle")
    small = dict(candidates=2, rerank_depth=3, top_k=3)  # a first stage too shallow to find the rows itself
    off = make(index, llm=ScriptedLLM(routes=[route]), router="llm", **small)
    off.retrieve("what pimple type does each season rubber have", 3)
    p = make(index, llm=ScriptedLLM(routes=[route]), router="llm", structured_fetch=True, **small)
    p.retrieve("what pimple type does each season rubber have", 3)
    assert p.last_timing["n_fetched"] >= 2 and p.last_timing["pool_size"] == off.last_timing["pool_size"] + p.last_timing["n_fetched"]
    capped = make(index, llm=ScriptedLLM(routes=[route]), router="llm", structured_fetch=True, fetch_max_rows=2, **small)
    capped.retrieve("what pimple type does each season rubber have", 3)
    assert capped.last_timing["n_fetched"] == 0  # 3 rows > cap: skipped, not truncated


def test_grader_retries_once_then_falls_back(index):
    llm = ScriptedLLM(grades=[EvidenceGrade(verdict="insufficient", missing="ma long olympic"),
                              EvidenceGrade(verdict="insufficient", missing="")])
    p = make(index, llm=llm, grader="llm", fallback="abstain")
    ans = p.answer("who won in 2016")
    assert ans.text == ABSTAIN_TEXT and ans.info["retries"] == 1 and ans.info["fallback"]
    assert llm.calls == ["EvidenceGrade", "EvidenceGrade"]  # bounded: one retry, no generation
    assert ans.info["retry_query"] == "ma long olympic" and "d7#c0" in ids(ans.retrieved)

    ok = ScriptedLLM(grades=[EvidenceGrade(verdict="partial", missing="toss"),
                             EvidenceGrade(verdict="partial", missing="x")])
    ans = make(index, llm=ok, grader="llm").answer("toss height")
    assert ans.text == "answer [S1]" and ans.info["retries"] == 1 and not ans.info["fallback"]
    assert ans.info["extra_cost_usd"] == pytest.approx(0.002)  # two grader calls; generation not "extra"


def test_no_grader_generates_directly(index):
    llm = ScriptedLLM()
    ans = make(index, llm=llm).answer("toss height")
    assert llm.calls == ["chat"] and ans.info["grade"] is None and len(ans.retrieved) == 3


# ---------------------------------------------------------------- tracing

class FakeLangfuse:
    def __init__(self):
        self.spans = []

    def start_as_current_observation(self, name, as_type="span", **kw):
        spans = self.spans

        class Span:
            def __enter__(self):
                self.rec = {"name": name, "type": as_type, "updates": {}}
                spans.append(self.rec)
                return self

            def __exit__(self, *a):
                return False

            def update(self, **u):
                self.rec["updates"].update(u)
        return Span()

    def get_current_trace_id(self):
        return "trace-1"

    def flush(self):
        pass


def test_tracing_is_a_noop_by_default_and_never_changes_outputs(index):
    assert not Tracer(enabled=False).active
    with Tracer(enabled=False).span("x") as s:
        assert s is NOOP
    fake = FakeLangfuse()
    grades = [EvidenceGrade(verdict="sufficient", missing="")]
    plain = make(index, llm=ScriptedLLM(grades=list(grades)), grader="llm").answer("toss height")
    traced = make(index, llm=ScriptedLLM(grades=list(grades)), grader="llm", tracer=Tracer(client=fake)).answer("toss height")
    assert (traced.text, ids(traced.retrieved)) == (plain.text, ids(plain.retrieved))
    assert [s["name"] for s in fake.spans] == ["rag_query", "route", "retrieve", "grade", "generate"]
    gen = next(s for s in fake.spans if s["name"] == "generate")
    assert gen["type"] == "generation" and gen["updates"]["usage_details"] == {"input": 500, "output": 20}
    assert traced.info["trace_id"] == "trace-1" and plain.info["trace_id"] is None


def test_registered():
    with pytest.raises(SystemExit):
        load_pipeline("phase5_routing", {"no_such_knob": "1"})
