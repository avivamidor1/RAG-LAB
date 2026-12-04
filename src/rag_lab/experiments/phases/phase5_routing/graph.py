"""The Phase 5 pipeline as a LangGraph state machine.

  START -> route --(rulebook & rewrite on)--> rewrite --> retrieve
                 \\-----------(otherwise)---------------> retrieve
  retrieve -> END                                          (retrieval graph: what run_eval scores)
  retrieve --(grader on)--> grade --(sufficient)--> generate -> END    (answer graph)
           \\--(grader off)--> generate                \\--(not, retries left)--> retry -> grade
                                                         \\--(insufficient, none left)--> fallback -> END

Every node returns a partial state update. `timings` and `costs` are summed per key across
nodes (a retry adds its own retrieve and rerank time), `llm_calls` is appended to. Each node runs
inside a tracer span; with tracing off the span is a no-op.

Nodes never call each other: the edges are the only control flow, so the trace and the graph
picture are the whole story.
"""

import operator
import threading
import time
from typing import Annotated, Any, TypedDict

from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from rag_lab.core.types import Answer, LLMResult, RetrievedChunk
from rag_lab.experiments.phases.phase3_chunking.fusion import rrf
from rag_lab.experiments.phases.phase3_chunking.generation import build_messages, parse_citations
from rag_lab.experiments.phases.phase4_rerank.query import SearchQuery, transform
from rag_lab.experiments.phases.phase5_routing.backend import SearchFilter, hybrid


def add_numbers(a: dict | None, b: dict | None) -> dict:
    out = dict(a or {})
    for k, v in (b or {}).items():
        out[k] = out.get(k, 0) + v
    return out


def merge(a: dict | None, b: dict | None) -> dict:
    return {**(a or {}), **(b or {})}


class RAGState(TypedDict, total=False):
    question: str
    k: int  # how many chunks to return / generate from
    route: dict  # Route.to_dict()
    filter: SearchFilter  # what retrieval is restricted to (empty = nothing)
    queries: list[SearchQuery]  # first-stage searches; default: the question itself
    llm_output: str | None  # the rewrite LLM's raw text
    pool: list[int]  # chunk indexes the reranker saw (first stage + structured fetch [+ retry])
    retrieved: list[RetrievedChunk]  # top k after reranking
    grade: dict  # latest evidence grade
    retries: int
    answer: Answer
    fallback: bool
    info: Annotated[dict, merge]  # small facts for reports: pool size, rows fetched...
    timings: Annotated[dict, add_numbers]  # seconds per stage
    costs: Annotated[dict, add_numbers]  # USD per stage
    llm_calls: Annotated[list, operator.add]  # one dict per LLM call (node, model, tokens, cost, latency)


GRADER_PROMPT_VERSION = "v1"
GRADER_PROMPT = """You check whether retrieved sources contain the information needed to answer a \
question about table tennis. Do not answer the question.

- sufficient: the sources state everything the question asks for.
- partial: the sources state some of it.
- insufficient: the sources state none of it.

If not sufficient, `missing` is one short search query (at most 12 words) for what is missing, \
in the words a document would use. If sufficient, `missing` is an empty string."""

ABSTAIN_TEXT = ("The provided sources do not contain the information needed to answer this question, "
                "even after a second search.")


class EvidenceGrade(BaseModel):
    verdict: Literal["sufficient", "partial", "insufficient"]
    missing: str


def route_filter(route: dict) -> SearchFilter:
    """The first-stage restriction a route implies: one source, plus its editions if it has any."""
    src = route.get("source")
    if src in ("rulebook", "larc", "wikipedia", "reddit"):
        return SearchFilter(sources=(src,), editions=tuple(route.get("editions") or ()) if src in ("rulebook", "larc") else ())
    return SearchFilter()  # unrouted or multi: search everything


def call_record(node: str, res: LLMResult) -> dict:
    return {"node": node, "model": res.model, "in": res.input_tokens, "out": res.output_tokens,
            "cost_usd": res.cost_usd, "latency_s": res.latency_s}


class RAGGraph:
    """Builds the two compiled graphs around a pipeline's components (index, models, router)."""

    def __init__(self, pipeline):
        self.p, self.cfg = pipeline, pipeline.cfg
        self._local = threading.local()  # per-thread query-embedding cache (evals answer in threads)
        self.retrieval = self._build(answer=False)
        self.answer = self._build(answer=True)

    # ------------------------------------------------------------------ building
    def _build(self, answer: bool):
        g = StateGraph(RAGState)
        g.add_node("route", self._traced("route", self.route))
        g.add_node("rewrite", self._traced("rewrite", self.rewrite, "generation"))
        g.add_node("retrieve", self._traced("retrieve", self.retrieve, "retriever"))
        g.add_edge(START, "route")
        g.add_conditional_edges("route", self.after_route, ["rewrite", "retrieve"])
        g.add_edge("rewrite", "retrieve")
        if not answer:
            g.add_edge("retrieve", END)
            return g.compile()
        g.add_node("grade", self._traced("grade", self.grade, "evaluator"))
        g.add_node("retry", self._traced("retry", self.retry, "retriever"))
        g.add_node("generate", self._traced("generate", self.generate, "generation"))
        g.add_node("fallback", self._traced("fallback", self.fallback))
        g.add_conditional_edges("retrieve", lambda s: "grade" if self.cfg.grader != "none" else "generate",
                                ["grade", "generate"])
        g.add_conditional_edges("grade", self.after_grade, ["generate", "retry", "fallback"])
        g.add_edge("retry", "grade")
        g.add_edge("generate", END)
        g.add_edge("fallback", END)
        return g.compile()

    def _traced(self, name: str, fn, as_type: str = "span"):
        def run(state: RAGState) -> dict:
            t0 = time.perf_counter()
            with self.p.tracer.span(name, as_type=as_type, input=_span_input(name, state)) as span:
                out = fn(state)
                extra = {}
                calls = out.get("llm_calls") or []
                if as_type == "generation" and calls:
                    c = calls[-1]
                    extra = {"model": c["model"], "usage_details": {"input": c["in"], "output": c["out"]},
                             "cost_details": {"total": c["cost_usd"]}}
                span.update(output=_span_output(name, out), **extra)
            out["timings"] = add_numbers(out.get("timings"), {f"node_{name}_s": time.perf_counter() - t0})
            return out
        return run

    # ------------------------------------------------------------------ edges
    def after_route(self, s: RAGState) -> str:
        return "rewrite" if self.cfg.rewrite == "rulebook" and s["route"].get("source") == "rulebook" else "retrieve"

    def after_grade(self, s: RAGState) -> str:
        verdict = s["grade"]["verdict"]
        if verdict == "sufficient":
            return "generate"
        if s.get("retries", 0) < self.cfg.max_retries:
            return "retry"
        return "fallback" if verdict == "insufficient" else "generate"

    # ------------------------------------------------------------------ retrieval helpers
    def _first_stage(self, queries: list[SearchQuery], n: int, flt: SearchFilter | None) -> list[int]:
        """Hybrid search per query (with the filter), fused across queries by RRF (as in Phase 4)."""
        lists = []
        for q in queries:
            qvec = self._embed(q)
            lists.append(hybrid(self.p.backend, qvec, q.bm25_text, n, self.cfg.candidates, self.cfg.rrf_k, flt))
        if len(lists) == 1:
            return [i for i, _ in lists[0]]
        return [i for i, _ in rrf([[i for i, _ in hits] for hits in lists], k=self.cfg.rrf_k)[:n]]

    def _embed(self, q: SearchQuery):
        cache = getattr(self._local, "qvecs", None)
        if cache is None:
            cache = self._local.qvecs = {}
        key = (q.dense_text, q.dense_is_passage)
        if key not in cache:
            prefix = "" if q.dense_is_passage else self.cfg.query_prefix
            cache[key] = self.p.embedder.embed_query(q.dense_text, prefix=prefix)
        return cache[key]

    def _structured_fetch(self, route: dict) -> list[int]:
        """All LARC rows of the routed supplier in the routed editions, if there aren't too many."""
        if route.get("source") != "larc" or not route.get("groups") or not route.get("editions"):
            return []
        flt = SearchFilter(sources=("larc",), editions=tuple(route["editions"]), groups=tuple(route["groups"]),
                           kinds=("larc_row",))
        rows = self.p.backend.fetch(flt, self.cfg.fetch_max_rows + 1)
        return [] if len(rows) > self.cfg.fetch_max_rows else rows

    def _rank(self, question: str, pool: list[int], k: int) -> tuple[list[RetrievedChunk], float]:
        chunks = self.p.backend.chunks
        cands = [RetrievedChunk(rank=r + 1, score=0.0, chunk=chunks[i]) for r, i in enumerate(pool)]
        t0 = time.perf_counter()
        if self.p.reranker:
            out = self.p.reranker.rerank(question, cands, k)
        else:  # no reranker: first-stage order; scores are only meaningful per list, so ranks only
            out = cands[:k]
        return out, time.perf_counter() - t0

    def _depth(self, k: int) -> int:
        return max(k, self.cfg.rerank_depth) if self.p.reranker else k

    # ------------------------------------------------------------------ nodes
    def route(self, s: RAGState) -> dict:
        self._local.qvecs = {}  # query embeddings, shared by this question's searches (and its retry)
        r = self.p.router.route(s["question"]).to_dict()
        flt = route_filter(r) if self.cfg.filter_mode != "none" else SearchFilter()
        out = {"route": r, "filter": flt, "retries": 0, "timings": {"route_s": r["latency_s"]},
               "costs": {"route_usd": r["cost_usd"]}}
        return out

    def rewrite(self, s: RAGState) -> dict:
        t = transform("multi", s["question"], self.p.llm, self.cfg.query_model, self.cfg.n_rewrites,
                      self.p.query_cache)
        res = LLMResult(t.llm_output or "", self.cfg.query_model, 0, 0, t.cost_usd, t.latency_s)
        return {"queries": t.queries, "llm_output": t.llm_output, "timings": {"transform_s": t.latency_s},
                "costs": {"transform_usd": t.cost_usd}, "llm_calls": [call_record("rewrite", res)]}

    def retrieve(self, s: RAGState) -> dict:
        q, k = s["question"], s["k"]
        queries = s.get("queries") or [SearchQuery(q, q)]
        flt, depth = s.get("filter") or SearchFilter(), self._depth(k)
        t0 = time.perf_counter()
        if flt and self.cfg.filter_mode == "hard":
            pool = self._first_stage(queries, depth, flt)
        elif flt and self.cfg.filter_mode == "union":
            pool = _dedupe(self._first_stage(queries, depth, None) + self._first_stage(queries, depth, flt))
        else:
            pool = self._first_stage(queries, depth, None)
        fetched = self._structured_fetch(s["route"]) if self.cfg.structured_fetch else []
        new_rows = [i for i in fetched if i not in set(pool)]
        pool = pool + new_rows
        retrieve_s = time.perf_counter() - t0
        retrieved, rerank_s = self._rank(q, pool, k)
        return {"pool": pool, "retrieved": retrieved, "timings": {"retrieve_s": retrieve_s, "rerank_s": rerank_s},
                "info": {"pool_size": len(pool), "n_fetched": len(new_rows), "n_queries": len(queries)}}

    def grade(self, s: RAGState) -> dict:
        context = build_messages(s["question"], s["retrieved"])[1]["content"]
        try:
            g, res = self.p.llm.parse([{"role": "system", "content": GRADER_PROMPT},
                                       {"role": "user", "content": context}],
                                      model=self.cfg.grader_model, schema=EvidenceGrade, temperature=0.0,
                                      max_tokens=120)
        except Exception as e:  # a failed grader must not fail the question: generate as if sufficient
            return {"grade": {"verdict": "sufficient", "missing": "", "error": type(e).__name__,
                              "attempt": s.get("retries", 0)}}
        return {"grade": {**g.model_dump(), "attempt": s.get("retries", 0)},
                "timings": {"grade_s": res.latency_s}, "costs": {"grade_usd": res.cost_usd},
                "llm_calls": [call_record("grade", res)]}

    def retry(self, s: RAGState) -> dict:
        """One corrective search: no filter (a misroute is the first suspect), the question plus the
        grader's description of what is missing; new candidates join the old pool, all reranked."""
        q, k = s["question"], s["k"]
        missing = (s["grade"].get("missing") or "").strip()
        queries = [SearchQuery(q, q)] + ([SearchQuery(missing, missing)] if missing and missing.lower() != q.lower() else [])
        t0 = time.perf_counter()
        pool = _dedupe(list(s.get("pool") or []) + self._first_stage(queries, self._depth(k), None))
        retrieve_s = time.perf_counter() - t0
        retrieved, rerank_s = self._rank(q, pool, k)
        return {"pool": pool, "retrieved": retrieved, "retries": s.get("retries", 0) + 1,
                "timings": {"retrieve_s": retrieve_s, "rerank_s": rerank_s},
                "info": {"pool_size": len(pool), "retry_query": missing}}

    def generate(self, s: RAGState) -> dict:
        q, retrieved = s["question"], s["retrieved"]
        messages = build_messages(q, retrieved)
        res = self.p.llm.chat(messages, model=self.cfg.gen_model, temperature=self.cfg.temperature,
                              max_tokens=self.cfg.max_output_tokens)
        cited, invalid = parse_citations(res.text, retrieved)
        ans = Answer(question=q, text=res.text, retrieved=retrieved, cited_chunk_ids=cited,
                     invalid_citations=invalid, llm=res, messages=messages)
        return {"answer": ans, "timings": {"generate_s": res.latency_s}, "costs": {"generate_usd": res.cost_usd},
                "llm_calls": [call_record("generate", res)]}

    def fallback(self, s: RAGState) -> dict:
        if self.cfg.fallback == "generate":
            return {**self.generate(s), "fallback": True}
        messages = build_messages(s["question"], s["retrieved"])  # kept: the judge sees what was found
        res = LLMResult(ABSTAIN_TEXT, "fallback", 0, 0, 0.0, 0.0)
        ans = Answer(question=s["question"], text=ABSTAIN_TEXT, retrieved=s["retrieved"], cited_chunk_ids=[],
                     invalid_citations=[], llm=res, messages=messages)
        return {"answer": ans, "fallback": True}


def _dedupe(ids: list[int]) -> list[int]:
    seen, out = set(), []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out


def _span_input(name: str, s: dict) -> Any:
    if name == "route":
        return {"question": s.get("question")}
    if name in ("retrieve", "retry"):
        flt = s.get("filter")
        return {"queries": [q.dense_text for q in (s.get("queries") or [])] or [s.get("question")],
                "filter": flt.to_dict() if flt else {}}
    if name == "grade":
        return {"chunks": [r.chunk.chunk_id for r in s.get("retrieved") or []]}
    return None


def _span_output(name: str, out: dict) -> Any:
    if name == "route":
        return {"route": out["route"], "filter": out["filter"].to_dict()}
    if name in ("retrieve", "retry"):
        return {"top": [{"chunk": r.chunk.chunk_id, "score": round(r.score, 3)} for r in out["retrieved"]],
                **out.get("info", {})}
    if name == "rewrite":
        return {"queries": [q.dense_text for q in out["queries"]]}
    if name == "grade":
        return out["grade"]
    if name in ("generate", "fallback"):
        return {"answer": out["answer"].text, "fallback": out.get("fallback", False)}
    return None
