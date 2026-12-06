"""Request and response bodies (the OpenAPI schema at /docs comes from these)."""

from typing import Literal

from pydantic import BaseModel, Field

THREAD_ID = r"^[A-Za-z0-9_-]{1,64}$"  # chosen by the client; no user accounts here


RouteMode = Literal["off", "jev"]


class SearchRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    include_text: bool = False
    route: RouteMode | None = None  # None: the server default (off); "jev": TypeSafe Jev, policy "edition"


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)
    include_text: bool = False
    # Optional. Absent: a stateless single turn. Present: the conversation with that id is continued
    # (or started, if new); follow-ups are rewritten into standalone questions before the search.
    thread_id: str | None = Field(default=None, pattern=THREAD_ID)
    route: RouteMode | None = None  # as in SearchRequest


class Source(BaseModel):
    label: str  # "S1": the marker the answer cites
    rank: int
    chunk_id: str
    doc_id: str
    source: str  # rulebook | larc | wikipedia | reddit
    title: str
    header: str
    edition: str | None = None
    score: float  # cross-encoder score
    cited: bool = False
    text: str | None = None


class Citation(BaseModel):
    label: str  # "S2", as written in the answer
    rank: int  # 2: the source it points at
    chunk_id: str


class Route(BaseModel):
    """route_filters (v1.2): the filters Jev predicted and whether they were applied."""
    method: str  # "jev"
    applied: bool  # False: the search ran unfiltered (low confidence, mixed, error, not configured)
    filters: dict[str, str] = {}  # {"source": "larc", "edition": "2017A"} when applied
    probabilities: dict[str, dict[str, float]] = {}  # {"source": {...}, "edition": {...}}
    reason: str
    threshold: float
    model: str | None = None
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    cached: bool = False
    error: str | None = None
    prompt: str | None = None  # Jev label version
    policy: str | None = None  # what the labels may filter: v1 | v2 | edition
    dedupe: bool = False  # v2: no edition named -> cross-edition rulebook copies collapsed
    collapsed: list[str] = []  # chunk ids removed as copies


class Dedupe(BaseModel):
    """Cross-edition rulebook copies collapsed before the top k (H9 final: on by default)."""
    on: bool
    by: Literal["jev", "auto", "off"]  # jev: P(no edition) >= 0.9; auto: the query names no edition/year
    collapsed: list[str] = []


class Timings(BaseModel):
    contextualize_ms: float = 0.0  # follow-up rewrite (0 on first turns and stateless calls)
    route_ms: float = 0.0  # route_filters (0 when routing is off)
    search_ms: float  # query embedding + first-stage hybrid search
    rerank_ms: float
    generate_ms: float = 0.0
    graph_overhead_ms: float
    total_ms: float  # inside the pipeline, excluding queueing
    queued_ms: float = 0.0


class LLMCall(BaseModel):
    node: str  # contextualize | generate
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    error: str | None = None  # a failed rewrite falls back to the message as typed


class SearchResponse(BaseModel):
    request_id: str
    question: str
    sources: list[Source]
    latency: Timings
    backend: str
    route: Route | None = None  # None when routing is off
    dedupe: Dedupe | None = None


class AskResponse(SearchResponse):
    answer: str
    citations: list[str]  # labels cited, in order of first use
    citation_refs: list[Citation]  # the same, resolved to chunks
    invalid_citations: list[str]  # labels cited that weren't in the context
    thread_id: str | None = None
    search_query: str  # what was searched: the question, or its standalone rewrite on a follow-up
    rewritten: bool
    model: str
    cost_usd: float
    trace_id: str | None = None
    trace_url: str | None = None  # the trace in the local Langfuse UI, when tracing is on
    graph_path: list[str] = []  # LangGraph nodes run: [contextualize,] retrieve, generate
    llm_calls: list[LLMCall] = []


class TurnOut(BaseModel):
    question: str
    search_query: str
    answer: str
    cited: list[str]


class ThreadResponse(BaseModel):
    thread_id: str
    turns: list[TurnOut]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded", "starting", "unavailable"]
    backend: str
    qdrant: dict
    models_loaded: bool
    llm_configured: bool
    startup_s: float | None = None
    warmup_s: float | None = None
    max_concurrency: int
    in_flight: int
    config: dict
    git: str | None = None
    tracing: bool = False
    routing: dict = {}  # {"default": "off", "selectable": bool, "router": reason, "policy": "edition"}


class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: str
