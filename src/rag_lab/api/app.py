"""FastAPI layer: GET / (web UI), POST /ask, POST /search, GET /threads/{thread_id}, GET /health.

  uv run uvicorn rag_lab.api.app:app --host 127.0.0.1 --port 8000

The pipeline is synchronous and CPU-bound (two torch models), so each request runs in a worker
thread behind a gate:

  - at most `max_concurrency` pipeline runs at once (its own thread pool of that size);
  - a request that can't get a slot within `queue_timeout_s` gets 503 + Retry-After;
  - a run longer than `request_timeout_s` gets 504. The thread can't be killed, so its slot is
    only released when it really finishes: a timeout never lets more work in than the cap.

Errors map to status codes and never leak stack traces or secrets: 422 bad input, 401 bad or
missing key (when RAG_LAB_API_KEY is set), 429 OpenAI rate limit, 502 LLM failed, 503 busy / backend
down / no LLM key / OpenAI quota exhausted, 504 timeout, 500 anything else (with the request id, logged).
"""

import asyncio
import hmac
import json
import logging
import pathlib
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, Path, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from rag_lab.api.schemas import (THREAD_ID, AskRequest, AskResponse, HealthResponse, SearchRequest, SearchResponse,
                                 ThreadResponse)
from rag_lab.api.service import BackendUnavailable, LLMNotConfigured, RAGService, UpstreamLLMError, new_request_id
from rag_lab.api.settings import Settings
from rag_lab.agent.graph import RouteUnavailable

log = logging.getLogger("rag_lab.api")
UI_FILE = pathlib.Path(__file__).parent / "static" / "index.html"


class ApiError(Exception):
    def __init__(self, status: int, error: str, detail: str, headers: dict | None = None):
        self.status, self.error, self.detail, self.headers = status, error, detail, headers or {}


class Gate:
    """Concurrency cap + queue timeout + request timeout around a dedicated thread pool."""

    def __init__(self, settings: Settings):
        self.s = settings
        self.sem = asyncio.Semaphore(settings.max_concurrency)
        self.pool = ThreadPoolExecutor(max_workers=settings.max_concurrency, thread_name_prefix="rag")
        self.in_flight = 0

    async def run(self, fn, *args) -> tuple[dict, float]:
        t0 = time.perf_counter()
        try:
            await asyncio.wait_for(self.sem.acquire(), self.s.queue_timeout_s)
        except TimeoutError:
            raise ApiError(503, "busy", f"all {self.s.max_concurrency} slots busy for {self.s.queue_timeout_s:.0f}s",
                           {"Retry-After": str(max(1, round(self.s.queue_timeout_s / 2)))}) from None
        queued_s = time.perf_counter() - t0
        self.in_flight += 1

        def done(_):
            self.in_flight -= 1
            self.sem.release()

        fut = asyncio.get_running_loop().run_in_executor(self.pool, fn, *args)
        fut.add_done_callback(done)
        try:
            return await asyncio.wait_for(asyncio.shield(fut), self.s.request_timeout_s), queued_s
        except TimeoutError:
            raise ApiError(504, "timeout", f"no result within {self.s.request_timeout_s:.0f}s") from None


def create_app(settings: Settings | None = None, service: RAGService | None = None, warmup: bool | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    warmup = settings.warmup if warmup is None else warmup
    service = service or RAGService(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.gate = Gate(settings)
        if not service.ready:
            await asyncio.get_running_loop().run_in_executor(None, service.start, warmup)
        log.info(json.dumps({"event": "startup", "backend": service.backend_name, "startup_s": service.startup_s,
                             "warmup_s": service.warmup_s, "llm_configured": service.llm_ok}))
        yield
        app.state.gate.pool.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="rag-lab", version="0.8.0", lifespan=lifespan,
                  description="Table tennis RAG: hybrid search in Qdrant, cross-encoder rerank, cited answers, "
                              "multi-turn conversations by thread_id.")
    app.state.service, app.state.settings = service, settings

    def check_key(x_api_key: str | None = Header(default=None)):
        if settings.api_key and not (x_api_key and hmac.compare_digest(x_api_key, settings.api_key)):
            raise ApiError(401, "unauthorized", "missing or wrong X-API-Key")

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        request.state.request_id = new_request_id()
        t0 = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        # one structured line per request; never the question text, headers or keys
        log.info(json.dumps({"event": "request", "id": request.state.request_id, "path": request.url.path,
                             "status": response.status_code, "ms": round(1000 * (time.perf_counter() - t0), 1),
                             **getattr(request.state, "log_extra", {})}))
        return response

    @app.exception_handler(ApiError)
    async def api_error(request: Request, e: ApiError):
        rid = getattr(request.state, "request_id", "")
        return JSONResponse({"error": e.error, "detail": e.detail, "request_id": rid}, status_code=e.status,
                            headers=e.headers)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, e: Exception):
        rid = getattr(request.state, "request_id", "")
        log.exception(json.dumps({"event": "error", "id": rid, "type": type(e).__name__}))
        return JSONResponse({"error": "internal", "detail": f"unexpected {type(e).__name__}", "request_id": rid},
                            status_code=500)

    async def call(request: Request, fn, *args) -> dict:
        if not service.ready:
            raise ApiError(503, "starting", "models are still loading", {"Retry-After": "5"})
        try:
            out, queued_s = await request.app.state.gate.run(fn, *args)
        except BackendUnavailable as e:
            raise ApiError(503, "backend_unavailable", str(e), {"Retry-After": "5"}) from None
        except RouteUnavailable as e:
            raise ApiError(400, "route_unavailable", str(e)) from None
        except LLMNotConfigured as e:
            raise ApiError(503, "llm_not_configured", str(e)) from None
        except UpstreamLLMError as e:
            raise ApiError(e.status, e.error, str(e), {"Retry-After": str(e.retry_after)} if e.retry_after else None) from None
        out["latency"]["queued_ms"] = round(1000 * queued_s, 2)
        request.state.log_extra = {"rewritten": out.get("rewritten"), "backend": out.get("backend"),
                                   "pipeline_ms": out["latency"]["total_ms"], "queued_ms": out["latency"]["queued_ms"],
                                   "cost_usd": out.get("cost_usd", 0.0)}
        return {"request_id": request.state.request_id, **out}

    @app.get("/", include_in_schema=False)
    async def ui():
        """The chat UI: one static page that calls /ask and /threads (it holds no data or keys itself)."""
        return FileResponse(UI_FILE, media_type="text/html", headers={"Cache-Control": "no-cache"})

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        return Response(status_code=204)

    @app.post("/search", response_model=SearchResponse, dependencies=[Depends(check_key)])
    async def search(body: SearchRequest, request: Request):
        """Retrieval + rerank only. Free: no LLM call."""
        return await call(request, service.search, body.question, body.top_k, body.include_text, body.route)

    @app.post("/ask", response_model=AskResponse, dependencies=[Depends(check_key)])
    async def ask(body: AskRequest, request: Request):
        """Full answer with [S1]-style citations mapped to sources (one gpt-4.1-mini call; a follow-up in a
        thread adds one more, to rewrite it into a standalone question)."""
        return await call(request, service.ask, body.question, body.top_k, body.include_text, body.thread_id, body.route)

    @app.get("/threads/{thread_id}", response_model=ThreadResponse, dependencies=[Depends(check_key)])
    async def thread(request: Request, thread_id: str = Path(pattern=THREAD_ID)):
        """The turns of one conversation (empty for an unknown id)."""
        if not service.ready:
            raise ApiError(503, "starting", "models are still loading", {"Retry-After": "5"})
        return await asyncio.get_running_loop().run_in_executor(None, service.thread, thread_id)

    @app.get("/health", response_model=HealthResponse)
    async def health(request: Request):
        """200 when serving (status ok, or degraded on the NumPy fallback); 503 while starting or if Qdrant is down."""
        h = await asyncio.get_running_loop().run_in_executor(None, service.health)
        gate = getattr(request.app.state, "gate", None)
        h |= {"max_concurrency": settings.max_concurrency, "in_flight": gate.in_flight if gate else 0}
        return JSONResponse(HealthResponse(**h).model_dump(), status_code=200 if h["status"] in ("ok", "degraded") else 503)

    return app


def __getattr__(name: str):
    """`app` is built on first access, so importing this module (tests) loads no models."""
    if name == "app":
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
