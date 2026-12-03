"""Query transformation: change what is searched for, before retrieval.

A reranker can only reorder the candidates retrieval found. When the evidence isn't in the pool
at all (the question's words don't match the document's: "toss" vs "project the ball"), only a
different query can reach it. Three standard ways, each one LLM call per question:

  hyde       Hypothetical Document Embeddings: the LLM writes a passage that *would* answer the
             question, in the style of the corpus, and that passage is embedded instead of the
             question. Documents look like documents, not like questions. BM25 keeps the original
             question (an invented passage would add invented keywords). Risk: on a question
             with a false premise or no answer, the invented passage is confidently wrong and
             pulls in text that matches the invention.
  multi      Multi-query: the question plus rewrites (synonyms, the official document's terms, a
             keyword version). Each is retrieved; the lists are fused with RRF. Risk: a rewrite
             drops the exact code or year that made the original match.
  decompose  A question about two things (two editions, before/after) becomes self-contained
             sub-questions, each retrieved, fused with RRF; one-part questions pass through.

Outputs are cached by (model, prompt version, mode, n, question): reruns are free and identical,
and the LLM's latency and cost are stored with them so reports still show the real cost.
"""

import hashlib
import json
import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

from rag_lab.common.config import CACHE_DIR

QUERY_PROMPT_VERSION = "v1"  # bump when a prompt changes: cached outputs are keyed by it

CORPUS = ("ITTF Handbook/Statutes rulebooks (editions 2018-2026), ITTF Lists of Authorised Racket "
          "Coverings (LARC: supplier, code, product, pimple type), table tennis Wikipedia articles, "
          "and Reddit r/tabletennis threads")

PROMPTS = {
    "hyde": (
        f"You help a search engine over: {CORPUS}.\n"
        "Write one short passage (2-5 sentences) that would answer the user's question, in the "
        "style of the document it would most likely come from (rulebook wording, a LARC table row, "
        "an encyclopedia sentence, or a forum comment). Keep every name, number, code, edition and "
        "year from the question. Write only the passage, no preamble."),
    "multi": (
        f"You help a search engine over: {CORPUS}.\n"
        "Rewrite the user's question {n} different ways to find the documents that answer it: "
        "use synonyms, the terms an official document would use, and one short keyword-only version. "
        "Keep every name, number, code, edition and year exactly. "
        "Output exactly {n} lines, one query per line, no numbering, nothing else."),
    "decompose": (
        f"You help a search engine over: {CORPUS}.\n"
        "If the user's question asks about two or more separate things (e.g. two editions, two "
        "people, before and after a date), split it into self-contained search queries, one per "
        "thing, each repeating every name, year and edition it needs (at most 4). If it asks about "
        "one thing, output the question unchanged. Output one query per line, nothing else."),
}


@dataclass(frozen=True)
class SearchQuery:
    """One first-stage search: what the dense side embeds, and what BM25 matches."""
    dense_text: str
    bm25_text: str
    dense_is_passage: bool = False  # True for HyDE: embed as a passage, without the query instruction


@dataclass
class Transformed:
    queries: list[SearchQuery]
    llm_output: str | None  # raw LLM text, kept for inspection (None when no LLM call)
    latency_s: float = 0.0  # of the original LLM call, even when served from cache
    cost_usd: float = 0.0


class QueryCache:
    def __init__(self, path: Path = CACHE_DIR / "query_transforms.sqlite"):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS q (key TEXT PRIMARY KEY, value TEXT)")
        self._lock = threading.Lock()

    def get(self, key: str) -> dict | None:
        with self._lock:
            row = self.db.execute("SELECT value FROM q WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, value: dict) -> None:
        with self._lock:
            self.db.execute("INSERT OR REPLACE INTO q VALUES (?, ?)", (key, json.dumps(value)))
            self.db.commit()


def cache_key(model: str, mode: str, n: int, question: str) -> str:
    raw = json.dumps([model, QUERY_PROMPT_VERSION, mode, n, question])
    return hashlib.sha256(raw.encode()).hexdigest()


def parse_lines(text: str, limit: int) -> list[str]:
    """One query per line; strips list markers and quotes the model may add anyway."""
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip().strip('"').strip()
        if line and line.lower() not in (q.lower() for q in out):
            out.append(line)
    return out[:limit]


def build_queries(mode: str, question: str, llm_output: str | None, n: int) -> list[SearchQuery]:
    original = SearchQuery(question, question)
    if mode == "none" or not llm_output:
        return [original]
    if mode == "hyde":
        return [SearchQuery(llm_output.strip(), question, dense_is_passage=True)]
    if mode == "multi":  # the original always stays in: rewrites add, never replace
        return [original] + [SearchQuery(q, q) for q in parse_lines(llm_output, n)
                             if q.lower() != question.lower()]
    subs = parse_lines(llm_output, 4)  # decompose
    if len(subs) <= 1:
        return [original]
    return [SearchQuery(q, q) for q in subs]


def transform(mode: str, question: str, llm, model: str, n: int = 3,
              cache: QueryCache | None = None) -> Transformed:
    if mode == "none":
        return Transformed([SearchQuery(question, question)], None)
    key = cache_key(model, mode, n, question)
    hit = cache.get(key) if cache else None
    if hit is None:
        system = PROMPTS[mode].replace("{n}", str(n))
        res = llm.chat([{"role": "system", "content": system}, {"role": "user", "content": question}],
                       model=model, temperature=0.0, max_tokens=300)
        hit = {"output": res.text, "latency_s": res.latency_s, "cost_usd": res.cost_usd}
        if cache:
            cache.put(key, hit)
    return Transformed(build_queries(mode, question, hit["output"], n), hit["output"],
                       hit["latency_s"], hit["cost_usd"])
