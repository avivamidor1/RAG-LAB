"""Phase 5 pipeline: the LangGraph graph behind the same `retrieve` / `answer` interface every
phase has, so run_eval, compare and the metrics work unchanged.

  retrieve(q, k)  runs the retrieval graph (route -> [rewrite] -> retrieve+rerank) and stores
                  per-stage timings, route and filter in `last_timing` (run_eval writes them to
                  retrieval.jsonl).
  answer(q)       runs the answer graph (... -> [grade -> retry] -> generate | fallback) and puts
                  route, grade, retries, timings, costs and the trace id in `Answer.info`
                  (answers_run<N>.jsonl), because answers run in threads and `last_timing` isn't
                  thread-safe.

With router=none and grader=none it returns exactly R1's chunks (tests/test_phase5_routing.py).
"""

import time

from rag_lab.core.embeddings import Embedder
from rag_lab.core.llm import make_llm
from rag_lab.core.types import Answer, RetrievedChunk
from rag_lab.experiments.phases.phase3_chunking import index as index_mod
from rag_lab.experiments.phases.phase4_rerank.config import RERANKERS
from rag_lab.experiments.phases.phase4_rerank.query import QueryCache
from rag_lab.experiments.phases.phase4_rerank.rerank import CrossEncoderReranker
from rag_lab.experiments.phases.phase5_routing.backend import NumpyBackend
from rag_lab.experiments.phases.phase5_routing.config import Phase5Config
from rag_lab.experiments.phases.phase5_routing.graph import RAGGraph
from rag_lab.experiments.phases.phase5_routing.router import Router, Vocab, default_route_cache
from rag_lab.experiments.phases.phase5_routing.tracing import Tracer

DEFAULT = object()  # "use the on-disk cache"; pass None for no cache (tests)


class Phase5Pipeline:
    name = "phase5_routing"
    config_cls = Phase5Config

    def __init__(self, cfg: Phase5Config | None = None, llm=None, fake_llm: bool = False, index=None,
                 embedder=None, reranker=None, query_cache=DEFAULT, route_cache=DEFAULT,
                 tracer: Tracer | None = None):
        self.cfg = cfg or Phase5Config()
        if self.cfg.retrieval != "hybrid_rrf":
            raise ValueError("Phase 5 searches through the SearchBackend with hybrid RRF only")
        dense, bm25, self.manifest = index or index_mod.load(self.cfg)  # tests inject a tiny index
        self.backend = NumpyBackend(dense, bm25)
        self.embedder = embedder or Embedder(self.cfg.embed_model)
        model_name = RERANKERS[self.cfg.reranker]
        self.reranker = reranker or (CrossEncoderReranker(model_name, self.cfg.rerank_max_length)
                                     if model_name else None)
        if query_cache is DEFAULT:
            query_cache = QueryCache() if self.cfg.rewrite != "none" and not fake_llm else None
        if route_cache is DEFAULT:
            route_cache = default_route_cache() if self.cfg.router == "llm" and not fake_llm else None
        self.query_cache = query_cache
        self.router = Router(self.cfg.router, Vocab.from_chunks(self.backend.chunks), lambda: self.llm,
                             self.cfg.router_model, route_cache, self.cfg.oracle_questions)
        self.tracer = tracer or Tracer(self.cfg.trace)
        self._llm, self._fake = llm, fake_llm
        self.graph = RAGGraph(self)
        self.last_timing: dict = {}

    @property
    def llm(self):
        if self._llm is None:  # created on first use: free runs (no router LLM, no grader) need no key
            self._llm = make_llm(fake=self._fake)
        return self._llm

    def describe(self) -> dict:
        manifest = {k: v for k, v in self.manifest.items() if k != "chunker_stats"}
        return {"pipeline": self.name, "index_dir": str(self.cfg.index_dir), "config": self.cfg.to_dict(),
                "reranker_model": RERANKERS[self.cfg.reranker], "backend": type(self.backend).__name__,
                "tracing": self.tracer.reason, "index_manifest": manifest}

    @staticmethod
    def _report(state: dict, wall_s: float) -> dict:
        """Flat, JSON-safe summary of one run through the graph."""
        t, c = state.get("timings", {}), state.get("costs", {})
        node_s = sum(v for k, v in t.items() if k.startswith("node_"))
        return {
            "route": state.get("route", {}).get("source"), "route_by": state.get("route", {}).get("by"),
            "editions": list(state.get("route", {}).get("editions") or []),
            "groups": list(state.get("route", {}).get("groups") or []),
            "filter": state["filter"].to_dict() if state.get("filter") else {},
            **state.get("info", {}),
            "grade": state.get("grade"), "retries": state.get("retries", 0), "fallback": state.get("fallback", False),
            "llm_output": state.get("llm_output"),
            # names run_eval's stage summary already knows (Phase 4), plus Phase 5's own
            "transform_s": t.get("transform_s", 0.0), "transform_cost_usd": c.get("transform_usd", 0.0),
            "rerank_s": t.get("rerank_s", 0.0), "retrieve_s": t.get("retrieve_s", 0.0),
            "route_s": t.get("route_s", 0.0), "route_cost_usd": c.get("route_usd", 0.0),
            "grade_s": t.get("grade_s", 0.0), "grade_cost_usd": c.get("grade_usd", 0.0),
            "wall_s": wall_s, "graph_overhead_s": max(0.0, wall_s - node_s),
            "extra_cost_usd": sum(v for k, v in c.items() if k != "generate_usd"),
        }

    def retrieve(self, question: str, k: int) -> list[RetrievedChunk]:
        t0 = time.perf_counter()
        with self.tracer.span("rag_retrieve", input={"question": question, "k": k}):
            state = self.graph.retrieval.invoke({"question": question, "k": k})
        self.last_timing = self._report(state, time.perf_counter() - t0)
        return state["retrieved"]

    def answer(self, question: str) -> Answer:
        t0 = time.perf_counter()
        with self.tracer.span("rag_query", input={"question": question}) as root:
            state = self.graph.answer.invoke({"question": question, "k": self.cfg.top_k})
            ans: Answer = state["answer"]
            root.update(output={"answer": ans.text, "route": state["route"].get("source")})
            trace_id = self.tracer.trace_id()
        ans.info = {**self._report(state, time.perf_counter() - t0), "trace_id": trace_id,
                    "llm_calls": state.get("llm_calls", [])}
        return ans
