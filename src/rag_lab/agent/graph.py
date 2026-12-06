"""The served agent: a LangGraph StateGraph over the production modules.

  START --(thread has earlier turns)--> contextualize --> retrieve --> generate --> END
        \\-----------(first turn)-------------------------^
With route="jev" (v1.2, off by default) a route_filters node runs right before retrieve, in every
compiled graph: ... --> route_filters --> retrieve. With route="off" the graphs are unchanged.

Compiled three ways from the same nodes:
  chat       with a checkpointer: `ask(question, thread_id)` continues a conversation
  single     no checkpointer: `answer(question)`, one stateless turn (what run_eval scores)
  retrieval  START -> retrieve -> END: `retrieve(question, k)` (run_eval's retrieval mode)

`RAGAgent` has the interface every phase pipeline has (name, config_cls, describe, retrieve,
answer, last_timing), so run_eval, compare and the benchmark table work unchanged:
  uv run python -m rag_lab.eval.run_eval --phase production --mode retrieval
"""

import time
import uuid

from langgraph.graph import END, START, StateGraph

from rag_lab.agent.memory import make_checkpointer, thread_config
from rag_lab.agent.nodes import AgentNodes
from rag_lab.agent.prompts import answer_messages
from rag_lab.agent.routing import JevRouter
from rag_lab.agent.state import AgentState
from rag_lab.agent.tracing import AgentTracer
from rag_lab.core.config import RERANKERS, RAGConfig
from rag_lab.core.llm import make_llm
from rag_lab.core.types import Answer, LLMResult, RetrievedChunk
from rag_lab.ingestion import index as index_mod
from rag_lab.retrieval.search import Retriever, build_backend

TURN_RESET = {"search_query": "", "rewritten": False, "route": {}, "dedupe": {}, "hits": [], "pool_size": 0, "answer": "", "citations": [],
              "invalid_citations": [], "llm_calls": [], "timings": {}}


def build_graph(nodes: AgentNodes, checkpointer=None, retrieval_only: bool = False):
    g = StateGraph(AgentState)
    g.add_node("retrieve", nodes.retrieve)
    first = "retrieve"
    if nodes.router is not None:
        g.add_node("route_filters", nodes.route_filters)
        g.add_edge("route_filters", "retrieve")
        first = "route_filters"
    if retrieval_only:
        g.add_edge(START, first)
        g.add_edge("retrieve", END)
        return g.compile()
    g.add_node("contextualize", nodes.contextualize)
    g.add_node("generate", nodes.generate)
    g.add_conditional_edges(START, nodes.after_start, {"contextualize": "contextualize", "retrieve": first})
    g.add_edge("contextualize", first)
    g.add_edge("retrieve", "generate")
    g.add_edge("generate", END)
    return g.compile(checkpointer=checkpointer)


class RouteUnavailable(ValueError):
    pass


class RAGAgent:
    name = "production"
    config_cls = RAGConfig

    def __init__(self, cfg: RAGConfig | None = None, llm=None, fake_llm: bool = False, index=None, index_dir=None,
                 embedder=None, reranker=None, qdrant_client=None, checkpointer=None, tracer: AgentTracer | None = None,
                 router=None):
        self.cfg = cfg or RAGConfig()
        if index_dir is not None:
            raise ValueError("the agent serves the configured index only (index_dir is for phase experiments)")
        dense, bm25, self.manifest = index or index_mod.load(self.cfg)  # tests inject a tiny index
        self.backend, self.backend_note = build_backend(self.cfg, dense, bm25, qdrant_client)
        self.retriever = Retriever(self.cfg, self.backend, embedder, reranker)
        self.tracer = tracer or AgentTracer(self.cfg.trace)
        self._llm, self._fake = llm, fake_llm
        if router is None and (self.cfg.route == "jev" or self.cfg.route_selectable):
            router = JevRouter(self.cfg.route_threshold, self.cfg.route_model, self.cfg.route_provider,
                               self.cfg.route_cache or None, prompt=self.cfg.route_prompt,
                               policy=self.cfg.route_policy if self.cfg.route_prompt != "v1" else "v1")
        elif self.cfg.route not in ("off", "jev"):
            raise ValueError(f"route={self.cfg.route!r}; options: off, jev")
        self.router = router
        self.nodes = AgentNodes(self.cfg, self.retriever, lambda: self.llm, self.tracer, router)
        self.checkpointer = checkpointer if checkpointer is not None else make_checkpointer(self.cfg.checkpointer)
        self.chat = build_graph(self.nodes, self.checkpointer)
        self.single = build_graph(self.nodes)
        self.retrieval = build_graph(self.nodes, retrieval_only=True)
        self.last_timing: dict = {}

    @property
    def llm(self):
        if self._llm is None:  # created on first use: retrieval-only runs need no key
            self._llm = make_llm(fake=self._fake)
        return self._llm

    # ------------------------------------------------------------------ pipeline interface
    def describe(self) -> dict:
        manifest = {k: v for k, v in self.manifest.items() if k != "chunker_stats"}
        return {"pipeline": self.name, "index_dir": str(self.cfg.index_dir), "config": self.cfg.to_dict(),
                "reranker_model": RERANKERS[self.cfg.reranker], "backend": type(self.backend).__name__,
                "backend_note": self.backend_note, "checkpointer": type(self.checkpointer).__name__,
                "tracing": self.tracer.reason, "router": self.router.reason if self.router else "off",
                "index_manifest": manifest}

    @staticmethod
    def report(state: dict, wall_s: float) -> dict:
        t = state.get("timings") or {}
        calls = [c for c in state.get("llm_calls") or [] if "cost_usd" in c]
        route = state.get("route") or {}
        return {"rewritten": state.get("rewritten", False), "search_query": state.get("search_query"), "route": route,
                "dedupe": state.get("dedupe") or {},
                "pool_size": state.get("pool_size"), **{k: round(v, 6) for k, v in t.items()},
                "wall_s": wall_s, "graph_overhead_s": max(0.0, wall_s - sum(t.values())),
                "n_llm_calls": len(calls), "extra_cost_usd": sum(c["cost_usd"] for c in calls if c["node"] != "generate") + route.get("cost_usd", 0.0)}

    def _config(self, thread_id: str | None = None) -> dict:
        cfg = self.tracer.invoke_config(thread_id)
        if thread_id:
            cfg = {**cfg, **thread_config(thread_id)}
        return cfg

    @staticmethod
    def _trace_id(config: dict) -> str | None:
        handler = (config.get("callbacks") or [None])[0]
        return getattr(handler, "last_trace_id", None)

    def _mode(self, route: str | None) -> dict:
        """The turn's routing mode: a request may pick "jev" only when a router was built."""
        mode = route or self.cfg.route
        if mode not in ("off", "jev"):
            raise ValueError(f"route={mode!r}; options: off, jev")
        if mode == "jev" and self.router is None:
            raise RouteUnavailable("Jev routing isn't wired in this server (route_selectable is off)")
        return {"route_mode": mode}

    def search(self, question: str, k: int, route: str | None = None) -> tuple[list[RetrievedChunk], dict]:
        """Thread-safe retrieval: (chunks, report). The API calls this; run_eval calls retrieve()."""
        t0 = time.perf_counter()
        state = self.retrieval.invoke({"question": question, "k": k, **TURN_RESET, **self._mode(route)}, config=self._config())
        return self.nodes.resolve(state["hits"]), self.report(state, time.perf_counter() - t0)

    def retrieve(self, question: str, k: int) -> list[RetrievedChunk]:
        retrieved, self.last_timing = self.search(question, k)
        return retrieved

    def _answer(self, state: dict, question: str, wall_s: float, thread_id: str | None, config: dict) -> Answer:
        gen = next(c for c in state["llm_calls"] if c.get("node") == "generate")
        llm = LLMResult(state["answer"], gen["model"], gen["in"], gen["out"], gen["cost_usd"], gen["latency_s"])
        retrieved = self.nodes.resolve(state["hits"])
        return Answer(question=question, text=state["answer"], retrieved=retrieved,
                      cited_chunk_ids=[c["chunk_id"] for c in state["citations"]],
                      invalid_citations=state["invalid_citations"], llm=llm,
                      messages=answer_messages(state["search_query"], retrieved),  # what generate sent
                      info={**self.report(state, wall_s), "thread_id": thread_id, "citations": state["citations"],
                            "llm_calls": state["llm_calls"], "trace_id": self._trace_id(config)})

    def answer(self, question: str, k: int | None = None, route: str | None = None) -> Answer:
        """One stateless turn (no checkpointer, never rewritten): what run_eval's full mode scores."""
        t0, config = time.perf_counter(), self._config()
        state = self.single.invoke({"question": question, "k": k or self.cfg.top_k, **TURN_RESET, **self._mode(route)},
                                   config=config)
        return self._answer(state, question, time.perf_counter() - t0, None, config)

    # ------------------------------------------------------------------ conversation
    def ask(self, question: str, thread_id: str | None = None, k: int | None = None,
            route: str | None = None) -> tuple[Answer, str]:
        """One turn of a conversation. A new thread id (or none) starts one; the same id continues it."""
        thread_id = thread_id or uuid.uuid4().hex
        t0, config = time.perf_counter(), self._config(thread_id)
        # durability="exit": one checkpoint per finished turn, not one per node (a turn that fails
        # midway is not saved, so the thread stays at its last complete turn)
        state = self.chat.invoke({"question": question, "k": k or self.cfg.top_k, **TURN_RESET, **self._mode(route)}, config=config,
                                 durability="exit")
        return self._answer(state, question, time.perf_counter() - t0, thread_id, config), thread_id

    def history(self, thread_id: str) -> list[dict]:
        snap = self.chat.get_state(thread_config(thread_id))
        return list((snap.values or {}).get("turns") or [])
