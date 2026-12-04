"""The service behind the API: one Phase 6 pipeline, built and warmed once, called from threads.

Only thread-safe entry points are used: each request invokes the compiled LangGraph graphs with
its own state (as `Phase5Pipeline.answer` does), never `retrieve()`, whose `last_timing` is shared.
Errors are classified so the HTTP layer can map them:

  BackendUnavailable  Qdrant unreachable or failing         -> 503
  LLMNotConfigured    no OPENAI_API_KEY                      -> 503 (/search still works)
  UpstreamLLMError    the LLM call failed                    -> 502
"""

import subprocess
import time
import uuid
from collections.abc import Callable

import httpx

from rag_lab.core.paths import ROOT
from rag_lab.core.types import RetrievedChunk
from rag_lab.core.config import apply_overrides
from rag_lab.experiments.phases.phase6_qdrant.backend import QdrantBackend
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config
from rag_lab.experiments.phases.phase6_qdrant.pipeline import Phase6Pipeline
from rag_lab.experiments.phases.phase7_api.settings import Settings

WARMUP_QUESTION = "How high must the ball be tossed in a legal service?"


class BackendUnavailable(Exception):
    pass


class LLMNotConfigured(Exception):
    pass


class UpstreamLLMError(Exception):
    pass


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


def default_factory(settings: Settings) -> Phase6Pipeline:
    return Phase6Pipeline(apply_overrides(Phase6Config(), settings.overrides) if settings.overrides else Phase6Config())


def source_dict(label: int, r: RetrievedChunk, cited: set[str], include_text: bool) -> dict:
    c, m = r.chunk, r.chunk.metadata
    return {"label": f"S{label}", "rank": r.rank, "chunk_id": c.chunk_id, "doc_id": c.doc_id, "source": c.source,
            "title": c.title, "header": m.get("header", ""), "edition": m.get("edition") or None,
            "score": round(float(r.score), 4), "cited": c.chunk_id in cited, "text": c.text if include_text else None}


def timings(report: dict, generate_s: float = 0.0) -> dict:
    ms = lambda s: round(1000 * s, 2)
    return {"route_ms": ms(report["route_s"]), "search_ms": ms(report["retrieve_s"]), "rerank_ms": ms(report["rerank_s"]),
            "generate_ms": ms(generate_s), "graph_overhead_ms": ms(report["graph_overhead_s"]),
            "total_ms": ms(report["wall_s"])}


class RAGService:
    def __init__(self, settings: Settings, factory: Callable[[Settings], Phase6Pipeline] = default_factory,
                 llm_check: Callable[[], bool] = llm_configured):
        self.settings, self._factory, self._llm_check = settings, factory, llm_check
        self.pipeline: Phase6Pipeline | None = None
        self.startup_s = self.warmup_s = None
        self.llm_ok = False
        self.git = git_sha()

    # ------------------------------------------------------------------ lifecycle
    def start(self, warmup: bool = True) -> None:
        t0 = time.perf_counter()
        self.pipeline = self._factory(self.settings)
        self.llm_ok = self._llm_check()
        if warmup:  # loads the embedder and cross-encoder weights and touches Qdrant
            t1 = time.perf_counter()
            self.pipeline.graph.retrieval.invoke({"question": f"{WARMUP_QUESTION} {uuid.uuid4().hex[:6]}", "k": 5})
            self.warmup_s = round(time.perf_counter() - t1, 2)
        self.startup_s = round(time.perf_counter() - t0, 2)

    @property
    def ready(self) -> bool:
        return self.pipeline is not None

    @property
    def backend_name(self) -> str:
        if not self.ready:
            return "none"
        return "qdrant" if isinstance(self.pipeline.backend, QdrantBackend) else "numpy"

    # ------------------------------------------------------------------ requests (run in worker threads)
    def search(self, question: str, k: int, include_text: bool = False) -> dict:
        p = self.pipeline
        t0 = time.perf_counter()
        try:
            state = p.graph.retrieval.invoke({"question": question, "k": k})
        except Exception as e:
            if _is_backend_error(e):
                raise BackendUnavailable(f"search backend failed: {type(e).__name__}") from e
            raise
        report = p._report(state, time.perf_counter() - t0)
        return {"question": question, "sources": [source_dict(i, r, set(), include_text)
                                                  for i, r in enumerate(state["retrieved"], 1)],
                "route": report["route"], "filters": report["filter"], "latency": timings(report),
                "backend": self.backend_name}

    def ask(self, question: str, k: int, include_text: bool = False) -> dict:
        if not self.llm_ok:
            raise LLMNotConfigured("OPENAI_API_KEY is not set; /search works without it")
        p = self.pipeline
        t0 = time.perf_counter()
        try:
            with p.tracer.span("rag_query", input={"question": question, "k": k}) as root:
                state = p.graph.answer.invoke({"question": question, "k": k})
                ans = state["answer"]
                root.update(output={"answer": ans.text, "route": state["route"].get("source")})
                trace_id = p.tracer.trace_id()
        except Exception as e:
            if _is_backend_error(e):
                raise BackendUnavailable(f"search backend failed: {type(e).__name__}") from e
            if _is_llm_error(e):
                raise UpstreamLLMError(f"LLM call failed: {type(e).__name__}") from e
            raise
        report = p._report(state, time.perf_counter() - t0)
        cited = set(ans.cited_chunk_ids)
        sources = [source_dict(i, r, cited, include_text) for i, r in enumerate(ans.retrieved, 1)]
        labels = [s["label"] for s in sources if s["cited"]]
        order = {cid: n for n, cid in enumerate(ans.cited_chunk_ids)}
        labels.sort(key=lambda lab: order[sources[int(lab[1:]) - 1]["chunk_id"]])
        return {"question": question, "answer": ans.text, "citations": labels,
                "invalid_citations": ans.invalid_citations, "sources": sources, "route": report["route"],
                "filters": report["filter"], "latency": timings(report, ans.llm.latency_s), "backend": self.backend_name,
                "model": ans.llm.model, "cost_usd": round(ans.llm.cost_usd + report["extra_cost_usd"], 6),
                "trace_id": trace_id}

    def health(self) -> dict:
        """Cheap readiness facts; the Qdrant probe has a short timeout so /health never hangs."""
        qdrant: dict = {"configured": False}
        status = "starting"
        if self.ready:
            status = "ok" if self.backend_name == "qdrant" else "degraded"
            b = self.pipeline.backend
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
                qdrant = {"configured": False, "note": self.pipeline.backend_note}
        cfg = self.pipeline.cfg if self.ready else None
        return {"status": status, "backend": self.backend_name, "qdrant": qdrant, "models_loaded": self.ready,
                "llm_configured": self.llm_ok, "startup_s": self.startup_s, "warmup_s": self.warmup_s,
                "config": {k: getattr(cfg, k) for k in ("search", "fusion", "bm25", "reranker", "rerank_depth",
                                                        "gen_model", "router", "grader")} if cfg else {},
                "git": self.git}


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]
