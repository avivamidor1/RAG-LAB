"""Data types shared by all phases and by the eval harness.

Every phase implements the `Pipeline` protocol. The eval harness only talks to
this interface, so the same harness (and the same metrics) score every phase.
"""

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol


@dataclass
class Chunk:
    chunk_id: str  # "<doc_id>#c<n>"
    doc_id: str
    source: str  # rulebook | larc | wikipedia | reddit
    title: str
    text: str
    char_start: int  # position of the chunk inside the document text
    char_end: int
    n_tokens: int
    metadata: dict[str, Any] = field(default_factory=dict)  # year, edition, date, page...

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RetrievedChunk:
    rank: int  # 1-based
    score: float
    chunk: Chunk


@dataclass
class LLMResult:
    text: str
    model: str  # the exact snapshot the API reports
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_s: float


@dataclass
class Answer:
    question: str
    text: str
    retrieved: list[RetrievedChunk]
    cited_chunk_ids: list[str]
    invalid_citations: list[str]  # labels the model cited that weren't in the context
    llm: LLMResult
    messages: list[dict]  # the exact prompt, kept for debugging
    info: dict = field(default_factory=dict)  # pipeline facts (Phase 5+: route, grade, retries, costs)


class Pipeline(Protocol):
    name: str

    def describe(self) -> dict: ...

    def retrieve(self, question: str, k: int) -> list[RetrievedChunk]: ...

    def answer(self, question: str) -> Answer: ...
