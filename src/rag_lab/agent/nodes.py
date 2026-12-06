"""The agent's three nodes. Each takes the state and returns a partial update; the edges in graph.py
are the only control flow.

  contextualize  follow-up turns only: the latest message + recent turns -> one standalone question
                 (gpt-4.1-mini, CONTEXTUALIZE_PROMPT). If the call fails, the raw message is searched.
  route_filters  (route="jev" only) TypeSafe Jev predicts source/edition filters for the search query;
                 applied only above the threshold, else the search is unfiltered (agent.routing).
                 Policy v2 also sets `dedupe`: retrieve then collapses cross-edition rulebook copies.
  retrieve       hybrid search + MiniLM rerank (retrieval.search.Retriever) for the search query;
                 stores hits as ids and scores.
  generate       resolves the hits to chunks, renders ANSWER_PROMPT, calls the generator, parses the
                 [S#] markers into typed citations, and appends the finished turn to `turns`.

The generator receives the standalone question, which on a first turn is the user's own message,
so a single turn sends exactly the Phase 3-7 prompt.
"""

import re
import time

from rag_lab.agent.prompts import answer_messages, contextualize_messages
from rag_lab.agent.state import AgentState, Citation, Hit, Turn
from rag_lab.agent.tracing import AgentTracer
from rag_lab.core.config import RAGConfig
from rag_lab.core.types import LLMResult, RetrievedChunk
from rag_lab.retrieval.backends import SearchFilter
from rag_lab.retrieval.dedupe import names_edition
from rag_lab.retrieval.search import Retriever


def parse_citations(answer: str, retrieved: list[RetrievedChunk]) -> tuple[list[Citation], list[str]]:
    """[S2], [S1, S3], [S1][S2] -> one Citation per cited chunk (first mention order), plus labels that
    point at no source. Same rules as agent.sources.parse_citations (a test checks they agree)."""
    cited: list[Citation] = []
    seen, invalid = set(), []
    for bracket in re.findall(r"\[([^\]]*S\d+[^\]]*)\]", answer):
        for n in re.findall(r"S(\d+)", bracket):
            i = int(n)
            if 1 <= i <= len(retrieved):
                cid = retrieved[i - 1].chunk.chunk_id
                if cid not in seen:
                    seen.add(cid)
                    cited.append(Citation(label=f"S{i}", rank=i, chunk_id=cid))
            elif f"S{i}" not in invalid:
                invalid.append(f"S{i}")
    return cited, invalid


def call_record(node: str, res: LLMResult) -> dict:
    return {"node": node, "model": res.model, "in": res.input_tokens, "out": res.output_tokens,
            "cost_usd": res.cost_usd, "latency_s": res.latency_s}


class AgentNodes:
    def __init__(self, cfg: RAGConfig, retriever: Retriever, llm_getter, tracer: AgentTracer, router=None):
        self.cfg, self.retriever, self._llm, self.tracer, self.router = cfg, retriever, llm_getter, tracer, router
        self._index = {c.chunk_id: i for i, c in enumerate(retriever.chunks)}

    # ------------------------------------------------------------------ helpers
    def resolve(self, hits: list[dict]) -> list[RetrievedChunk]:
        chunks = self.retriever.chunks
        return [RetrievedChunk(rank=h["rank"], score=h["score"], chunk=chunks[self._index[h["chunk_id"]]]) for h in hits]

    def _chat(self, node: str, messages: list[dict], model: str, temperature: float, max_tokens: int) -> LLMResult:
        with self.tracer.generation(node, model=model, input=messages) as g:
            res = self._llm().chat(messages, model=model, temperature=temperature, max_tokens=max_tokens)
            g.update(output=res.text, model=res.model,
                     usage_details={"input": res.input_tokens, "output": res.output_tokens},
                     cost_details={"total": res.cost_usd})
        return res

    @staticmethod
    def _timed(state: AgentState, **seconds) -> dict:
        return {**(state.get("timings") or {}), **seconds}

    # ------------------------------------------------------------------ edges
    @staticmethod
    def after_start(state: AgentState) -> str:
        """Only a thread with earlier turns needs its message rewritten."""
        return "contextualize" if state.get("turns") else "retrieve"

    # ------------------------------------------------------------------ nodes
    def contextualize(self, state: AgentState) -> dict:
        q, turns = state["question"], state["turns"][-self.cfg.history_turns:]
        messages = contextualize_messages(q, turns, self.cfg.history_turns, self.cfg.contextualize_prompt)
        t0 = time.perf_counter()
        try:
            res = self._chat("contextualize", messages, self.cfg.contextualize_model, 0.0, 120)
        except Exception as e:  # a failed rewrite must not fail the turn: search the raw message
            return {"search_query": q, "rewritten": False,
                    "timings": self._timed(state, contextualize_s=time.perf_counter() - t0),
                    "llm_calls": [*(state.get("llm_calls") or []), {"node": "contextualize", "error": type(e).__name__}]}
        rewrite = res.text.strip().strip('"').strip() or q
        return {"search_query": rewrite, "rewritten": rewrite != q,
                "timings": self._timed(state, contextualize_s=time.perf_counter() - t0),
                "llm_calls": [*(state.get("llm_calls") or []), call_record("contextualize", res)]}

    def route_filters(self, state: AgentState) -> dict:
        query = state.get("search_query") or state["question"]
        if (state.get("route_mode") or self.cfg.route) != "jev":  # selectable router, off for this turn
            return {"search_query": query}
        with self.tracer.generation("route_filters", model=self.cfg.route_model, input=query) as g:
            route = self.router.route(query)
            g.update(output={k: route.get(k) for k in ("filters", "applied", "reason", "probabilities")},
                     cost_details={"total": route.get("cost_usd", 0.0)})
        return {"search_query": query, "route": route,
                "timings": self._timed(state, route_s=route.get("latency_s", 0.0))}

    @staticmethod
    def search_filter(route: dict | None) -> SearchFilter | None:
        f = (route or {}).get("filters") or {}
        if not (route or {}).get("applied") or not f.get("source"):
            return None
        return SearchFilter(sources=(f["source"],), editions=(f["edition"],) if f.get("edition") else ())

    def retrieve(self, state: AgentState) -> dict:
        query = state.get("search_query") or state["question"]
        route = state.get("route") or {}
        if route:  # Jev decided (P(none) >= threshold)
            dedupe, by = bool(route.get("dedupe")), "jev"
        elif self.cfg.dedupe == "auto":
            dedupe, by = not names_edition(query), "auto"
        else:
            dedupe, by = False, "off"
        res = self.retriever.search(query, state.get("k") or self.cfg.top_k, self.search_filter(route), dedupe=dedupe)
        hits = [Hit(rank=r.rank, chunk_id=r.chunk.chunk_id, score=r.score).model_dump() for r in res.retrieved]
        out = {"search_query": query, "hits": hits, "pool_size": len(res.pool), "timings": self._timed(state, **res.timings),
               "dedupe": {"on": dedupe, "by": by, "collapsed": res.collapsed}}
        if route:
            out["route"] = {**route, "collapsed": res.collapsed}
        return out

    def generate(self, state: AgentState) -> dict:
        query = state.get("search_query") or state["question"]
        retrieved = self.resolve(state["hits"])
        messages = answer_messages(query, retrieved)
        res = self._chat("generate", messages, self.cfg.gen_model, self.cfg.temperature, self.cfg.max_output_tokens)
        citations, invalid = parse_citations(res.text, retrieved)
        turn = Turn(question=state["question"], search_query=query, answer=res.text,
                    cited=[c.chunk_id for c in citations])
        return {"answer": res.text, "citations": [c.model_dump() for c in citations], "invalid_citations": invalid,
                "timings": self._timed(state, generate_s=res.latency_s),
                "llm_calls": [*(state.get("llm_calls") or []), call_record("generate", res)],
                "turns": [turn.model_dump()]}
