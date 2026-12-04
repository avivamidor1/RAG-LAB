"""Request and response bodies (the OpenAPI schema at /docs comes from these)."""

from typing import Literal

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    include_text: bool = False


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)
    include_text: bool = False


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


class Timings(BaseModel):
    route_ms: float
    search_ms: float  # query embedding + first-stage hybrid search
    rerank_ms: float
    generate_ms: float = 0.0
    graph_overhead_ms: float
    total_ms: float  # inside the pipeline, excluding queueing
    queued_ms: float = 0.0


class SearchResponse(BaseModel):
    request_id: str
    question: str
    sources: list[Source]
    route: str | None
    filters: dict
    latency: Timings
    backend: str


class AskResponse(SearchResponse):
    answer: str
    citations: list[str]  # labels cited, in order of first use
    invalid_citations: list[str]  # labels cited that weren't in the context
    model: str
    cost_usd: float
    trace_id: str | None = None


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


class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: str
