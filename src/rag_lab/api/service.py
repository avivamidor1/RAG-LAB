"""The service behind the API: one RAGAgent, built and warmed once, called from worker threads.

Only thread-safe entry points are used: `agent.search` and `agent.answer` / `agent.ask`, which
invoke the compiled graphs with their own state (never `retrieve()`, whose `last_timing` is shared).
A request with a thread_id continues that conversation through the checkpointer; requests for one
thread are not expected to overlap (MAX_CONCURRENCY is 1; with more, the last write wins).
Errors are classified so the HTTP layer can map them:

  BackendUnavailable  Qdrant unreachable or failing         -> 503
  LLMNotConfigured    no OPENAI_API_KEY                      -> 503 (/search still works)
  UpstreamLLMError    the LLM call failed, by OpenAI's error code:
                        insufficient_quota (no credit / spend limit)  -> 503 llm_quota_exhausted
                        rate limit (429, any other code)              -> 429 llm_rate_limited + Retry-After
                        anything else                                 -> 502 llm_error
"""

import subprocess
import time
import uuid
from collections.abc import Callable

import httpx

from rag_lab.agent.graph import RAGAgent
from rag_lab.api.settings import Settings
from rag_lab.core.config import RAGConfig, apply_overrides
from rag_lab.core.paths import ROOT
from rag_lab.core.types import RetrievedChunk
from rag_lab.retrieval.qdrant import QdrantBackend

WARMUP_QUESTION = "How high must the ball be tossed in a legal service?"


class BackendUnavailable(Exception):
    pass


class LLMNotConfigured(Exception):
    pass


class UpstreamLLMError(Exception):
    def __init__(self, message: str, status: int = 502, error: str = "llm_error", retry_after: int | None = None):
        super().__init__(message)
        self.status, self.error, self.retry_after = status, error, retry_after


def classify_llm_error(e: Exception) -> UpstreamLLMError:
    """OpenAI's error code -> a status and a message a user can act on (never the key or request body)."""
    code, status = getattr(e, "code", None), getattr(e, "status_code", None)
    if code == "insufficient_quota":
        return UpstreamLLMError("OpenAI quota exhausted (insufficient_quota): add credit or raise the spend limit "
                                "at platform.openai.com > Settings > Billing. /search still works.",
                                503, "llm_quota_exhausted")
    if status == 429 or type(e).__name__ == "RateLimitError":
        return UpstreamLLMError("OpenAI rate limit reached: wait a few seconds and try again.", 429, "llm_rate_limited",
                                retry_after=10)
    return UpstreamLLMError(f"LLM call failed: {type(e).__name__}" + (f" ({code})" if code else ""))


def _is_backend_error(e: Exception) -> bool:
    return isinstance(e, httpx.TransportError) or type(e).__module__.startswith("qdrant_client") or (
        isinstance(e.__cause__, httpx.TransportError))


def _is_llm_error(e: Exception) -> bool:
    return type(e).__module__.startswith("openai")


def llm_configured() -> bool:
    from rag_lab.core.llm import _api_key

    try:
        _api_key()
        return True
    except RuntimeError:
        return False


def git_sha() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                              timeout=5).stdout.strip() or None
    except Exception:
        return None


def config_for(settings: Settings) -> RAGConfig:
    cfg = RAGConfig(checkpointer=settings.memory, route_selectable=True)  # the UI can switch Jev on per request
    return apply_overrides(cfg, settings.overrides) if settings.overrides else cfg


def default_factory(settings: Settings) -> RAGAgent:
    return RAGAgent(config_for(settings))


def source_dict(label: int, r: RetrievedChunk, cited: set[str], include_text: bool) -> dict:
    c, m = r.chunk, r.chunk.metadata
    return {"label": f"S{label}", "rank": r.rank, "chunk_id": c.chunk_id, "doc_id": c.doc_id, "source": c.source,
            "title": c.title, "header": m.get("header", ""), "edition": m.get("edition") or None,
            "score": round(float(r.score), 4), "cited": c.chunk_id in cited, "text": c.text if include_text else None}


def timings(report: dict) -> dict:
    ms = lambda s: round(1000 * (s or 0.0), 2)
    return {"contextualize_ms": ms(report.get("contextualize_s")), "route_ms": ms(report.get("route_s")),
            "search_ms": ms(report.get("embed_s", 0.0) + report.get("retrieve_s", 0.0)),
            "rerank_ms": ms(report.get("rerank_s")), "generate_ms": ms(report.get("generate_s")),
            "graph_overhead_ms": ms(report["graph_overhead_s"]), "total_ms": ms(report["wall_s"])}


def graph_path(calls: list[dict], routed: bool = False) -> list[str]:
    """The nodes one /ask ran, from its LLM call records (retrieve makes no LLM call)."""
    return ((["contextualize"] if any(c.get("node") == "contextualize" for c in calls) else [])
            + (["route_filters"] if routed else []) + ["retrieve", "generate"])


def llm_call(c: dict) -> dict:
    return {"node": c.get("node"), "model": c.get("model"), "input_tokens": c.get("in", 0), "output_tokens": c.get("out", 0),
            "cost_usd": c.get("cost_usd", 0.0), "latency_ms": round(1000 * (c.get("latency_s") or 0.0), 1),
            "error": c.get("error")}


def route_out(route: dict | None) -> dict | None:
    if not route:
        return None
    return {k: route.get(k) for k in ("method", "reason", "threshold", "model", "error")} | {
        "applied": bool(route.get("applied")), "cached": bool(route.get("cached")),
        "prompt": route.get("prompt"), "policy": route.get("policy"), "dedupe": bool(route.get("dedupe")), "collapsed": route.get("collapsed") or [],
        "filters": route.get("filters") or {}, "probabilities": route.get("probabilities") or {},
        "cost_usd": round(route.get("cost_usd", 0.0), 8), "latency_ms": round(1000 * route.get("latency_s", 0.0), 1)}


class RAGService:
    def __init__(self, settings: Settings, factory: Callable[[Settings], RAGAgent] = default_factory,
                 llm_check: Callable[[], bool] = llm_configured):
        self.settings, self._factory, self._llm_check = settings, factory, llm_check
        self.agent: RAGAgent | None = None
        self.startup_s = self.warmup_s = None
        self.llm_ok = False
        self.git = git_sha()

    # ------------------------------------------------------------------ lifecycle
    def start(self, warmup: bool = True) -> None:
        t0 = time.perf_counter()
        self.agent = self._factory(self.settings)
        self.llm_ok = self._llm_check()
        if warmup:  # loads the embedder and cross-encoder weights and touches Qdrant
            t1 = time.perf_counter()
            self.agent.search(f"{WARMUP_QUESTION} {uuid.uuid4().hex[:6]}", 5)
            self.warmup_s = round(time.perf_counter() - t1, 2)
        self.startup_s = round(time.perf_counter() - t0, 2)

    @property
    def ready(self) -> bool:
        return self.agent is not None

    @property
    def backend_name(self) -> str:
        if not self.ready:
            return "none"
        return "qdrant" if isinstance(self.agent.backend, QdrantBackend) else "numpy"

    # ------------------------------------------------------------------ requests (run in worker threads)
    def search(self, question: str, k: int, include_text: bool = False, route: str | None = None) -> dict:
        t0 = time.perf_counter()
        try:
            retrieved, report = self.agent.search(question, k, route)
        except Exception as e:
            if _is_backend_error(e):
                raise BackendUnavailable(f"search backend failed: {type(e).__name__}") from e
            raise
        report["wall_s"] = time.perf_counter() - t0
        return {"question": question, "sources": [source_dict(i, r, set(), include_text) for i, r in enumerate(retrieved, 1)],
                "latency": timings(report), "backend": self.backend_name, "route": route_out(report.get("route")),
                "dedupe": report.get("dedupe") or None}

    def ask(self, question: str, k: int, include_text: bool = False, thread_id: str | None = None,
            route: str | None = None) -> dict:
        if not self.llm_ok:
            raise LLMNotConfigured("OPENAI_API_KEY is not set; /search works without it")
        try:
            ans = self.agent.ask(question, thread_id, k, route)[0] if thread_id else self.agent.answer(question, k, route)
        except Exception as e:
            if _is_backend_error(e):
                raise BackendUnavailable(f"search backend failed: {type(e).__name__}") from e
            if _is_llm_error(e):
                raise classify_llm_error(e) from e
            raise
        info = ans.info
        cited = set(ans.cited_chunk_ids)
        sources = [source_dict(i, r, cited, include_text) for i, r in enumerate(ans.retrieved, 1)]
        refs = info["citations"]  # typed, in order of first use
        return {"question": question, "answer": ans.text, "citations": [c["label"] for c in refs],
                "citation_refs": refs, "invalid_citations": ans.invalid_citations, "sources": sources,
                "thread_id": thread_id, "search_query": info["search_query"], "rewritten": info["rewritten"],
                "latency": timings({**info, "generate_s": ans.llm.latency_s}), "backend": self.backend_name,
                "model": ans.llm.model, "cost_usd": round(ans.llm.cost_usd + info["extra_cost_usd"], 6),
                "trace_id": info.get("trace_id"), "trace_url": self.agent.tracer.trace_url(info.get("trace_id")),
                "route": route_out(info.get("route")), "dedupe": info.get("dedupe") or None,
                "graph_path": graph_path(info["llm_calls"], bool(info.get("route"))), "llm_calls": [llm_call(c) for c in info["llm_calls"]]}

    def thread(self, thread_id: str) -> dict:
        return {"thread_id": thread_id, "turns": self.agent.history(thread_id)}

    def health(self) -> dict:
        """Cheap readiness facts; the Qdrant probe has a short timeout so /health never hangs."""
        qdrant: dict = {"configured": False}
        status = "starting"
        if self.ready:
            status = "ok" if self.backend_name == "qdrant" else "degraded"
            b = self.agent.backend
            if isinstance(b, QdrantBackend):
                qdrant = {"configured": True, "collection": b.collection}
                try:
                    n = b.client.count(b.collection, exact=False, timeout=2).count
                    qdrant |= {"reachable": True, "points": n, "complete": n == len(b.chunks)}
                    if n != len(b.chunks):
                        status = "unavailable"
                except Exception as e:
                    qdrant |= {"reachable": False, "error": type(e).__name__}
                    status = "unavailable"
            else:
                qdrant = {"configured": False, "note": self.agent.backend_note}
        cfg = self.agent.cfg if self.ready else None
        return {"status": status, "backend": self.backend_name, "qdrant": qdrant, "models_loaded": self.ready,
                "llm_configured": self.llm_ok, "startup_s": self.startup_s, "warmup_s": self.warmup_s,
                "config": {k: getattr(cfg, k) for k in ("search", "fusion", "bm25", "reranker", "rerank_depth",
                                                        "gen_model", "contextualize_model", "checkpointer",
                                                        "route", "route_threshold", "route_policy", "dedupe")} if cfg else {},
                "routing": {"default": cfg.route, "policy": cfg.route_policy, "selectable": self.agent.router is not None,
                            "router": self.agent.router.reason if self.agent.router else "off"} if cfg else {},
                "git": self.git, "tracing": bool(self.ready and self.agent.tracer.active)}


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]
