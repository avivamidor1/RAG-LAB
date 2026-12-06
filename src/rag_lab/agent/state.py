"""What the agent graph carries, and what the checkpointer keeps per thread.

The checkpointer keeps only small, JSON-like values: chunk ids and scores, never Chunk objects or
chunk text (80k chunks live in Qdrant and the index; a hit is resolved by id when a node needs the
text). The generator's prompt isn't stored either: it is rebuilt from the hits on demand, byte for
byte (agent.prompts.answer_messages). Conversations checkpoint once per turn, at the end.

Per-turn fields are reset by the input of every invoke; `turns` is the only field that grows,
through its reducer, and is what a later turn reads as conversation history.
"""

import operator
from typing import Annotated, TypedDict

from pydantic import BaseModel


class Hit(BaseModel):
    """One retrieved chunk, by reference."""
    rank: int
    chunk_id: str
    score: float


class Citation(BaseModel):
    """An [S#] marker in the answer, resolved to the chunk it points at."""
    label: str  # "S2"
    rank: int  # 2: position in the sources the generator saw
    chunk_id: str


class Turn(BaseModel):
    question: str  # what the user wrote
    search_query: str  # what was searched: the question, or its standalone rewrite
    answer: str
    cited: list[str]  # chunk ids


class AgentState(TypedDict, total=False):
    # --- this turn (set by the invoke input; nodes fill the rest) ---------------------------
    question: str
    k: int
    search_query: str  # question, or contextualize's rewrite on a follow-up
    rewritten: bool
    route_mode: str  # "off" | "jev" for this turn (request override, else cfg.route)
    dedupe: dict  # retrieve: {"on", "by": "jev" | "auto" | "off", "collapsed"}
    route: dict  # route_filters: filters, applied, probabilities, reason ({} when routing is off)
    hits: list[dict]  # Hit.model_dump() per chunk, best first
    pool_size: int  # candidates the reranker scored
    answer: str
    citations: list[dict]  # Citation.model_dump()
    invalid_citations: list[str]  # labels that point at no source, e.g. "S9"
    llm_calls: list[dict]  # node, model, tokens, cost, latency per LLM call this turn
    timings: dict  # seconds per stage this turn
    # --- the conversation ---------------------------------------------------------------
    turns: Annotated[list[dict], operator.add]  # Turn.model_dump() per completed turn
