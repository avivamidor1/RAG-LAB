"""Query routing: which part of the corpus a question is about, and which editions / supplier.

Two layers:
  rules  Regexes and vocabularies read from the index itself (rulebook editions, LARC editions,
         LARC supplier names). Free and deterministic, but only fire on explicit cues ("LARC",
         "Handbook 2025", "on Reddit"). Most questions carry no cue, so rules leave them unrouted.
  llm    rules first; only when they don't fire, gpt-4.1-mini labels the source with a JSON
         schema (S1, 2026-12-04: rules were right on 33/34 questions they fired on). Editions and the supplier come from
         both layers, checked against the index's vocabularies (an edition the index doesn't
         have is dropped, not searched for). Cached per question, like the Phase 4 transforms.

Nothing here is written from the eval questions: no few-shot examples, no question wording.
The `oracle` router reads the gold sources of the *dev* questions to measure a ceiling; it
refuses the held-out test set (see config).
"""

import hashlib
import json
import re
import time
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from rag_lab.core.paths import CACHE_DIR
from rag_lab.core.types import Chunk
from rag_lab.experiments.phases.phase4_rerank.query import QueryCache

ROUTER_PROMPT_VERSION = "v1"  # bump when the prompt changes: cached routes are keyed by it

LARC_EDITION = re.compile(r"\b(20\d\d)(?:\s?([AB])\b|-(0[1-9]|1[0-2])\b)")  # case-sensitive: "2017 a rule" is not 2017A
YEAR = re.compile(r"\b(20\d\d)\b")
LARC_CUE = re.compile(r"\bLARC\b|authori[sz]ed (?:racket )?coverings?|racket coverings? list", re.I)
RULEBOOK_CUE = re.compile(r"\b(?:ITTF )?(?:handbook|statutes|laws of table tennis|"
                          r"regulations for (?:international|world title) competitions)\b", re.I)
REDDIT_CUE = re.compile(r"\breddit\b|\br/tabletennis\b|\bsubreddit\b|\bredditors?\b", re.I)

ROUTER_PROMPT = """You route questions to one part of a table tennis document collection.

Sources:
- rulebook: the ITTF Handbook / Statutes: laws of table tennis, regulations for competitions, \
the constitution, rankings and eligibility rules, equipment regulations. Editions 2018 to 2026.
- larc: the ITTF List of Authorised Racket Coverings: which rubbers are approved, their codes, \
pimple types (inverted, short pips out, long pips, anti), and suppliers. Editions such as 2016B, \
2017A, 2018B, 2026-04.
- wikipedia: encyclopedia articles: players, tournaments and their results, history, organisations.
- reddit: r/tabletennis community posts: advice, experiences, opinions, equipment recommendations.
- multi: the question clearly needs two different sources.

Return:
- source: one of the labels above.
- editions: every Handbook year or LARC edition the question names, as written (for example \
"2025" or "2018B"); an empty list if none.
- supplier: the equipment brand, only if the question is about LARC listings; otherwise null."""


class LLMRoute(BaseModel):
    source: Literal["rulebook", "larc", "wikipedia", "reddit", "multi"]
    editions: list[str]
    supplier: str | None


@dataclass
class Route:
    source: str | None = None  # rulebook | larc | wikipedia | reddit | multi | None (unrouted)
    editions: tuple[str, ...] = ()  # editions of `source` that exist in the index
    supplier: str | None = None
    groups: tuple[str, ...] = ()  # LARC supplier groups in the index matching `supplier`
    by: str = "none"  # which layer decided the source
    latency_s: float = 0.0  # of the original LLM call, even when served from cache
    cost_usd: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def supplier_names(group: str) -> list[str]:
    """'DOUBLE HAPPINESS / DHS (supplier 24)' -> ['double happiness', 'dhs']"""
    name = re.sub(r"\s*\(supplier\s*\d+\)\s*$", "", group, flags=re.I)
    return [n for n in (" ".join(p.lower().split()) for p in name.split("/")) if len(n) >= 3]


@dataclass
class Vocab:
    """What the index contains, so routes only point at things that exist."""
    editions: dict[str, set[str]]  # source -> editions
    suppliers: dict[str, set[str]]  # normalised supplier name -> LARC groups

    @classmethod
    def from_chunks(cls, chunks: list[Chunk]) -> "Vocab":
        editions, suppliers = defaultdict(set), defaultdict(set)
        for c in chunks:
            m = c.metadata
            if c.source in ("rulebook", "larc") and m.get("edition"):
                editions[c.source].add(str(m["edition"]))
            if m.get("kind") == "larc_row" and m.get("group"):
                for name in supplier_names(m["group"]):
                    suppliers[name].add(m["group"])
        return cls(dict(editions), dict(suppliers))

    def find_suppliers(self, text: str) -> list[str]:
        """Supplier names in the text (whole words), longest first, no name inside another."""
        low = " ".join(text.lower().split())
        found = [n for n in sorted(self.suppliers, key=len, reverse=True)
                 if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", low)]
        return [n for n in found if not any(n != o and n in o for o in found)]

    def groups_for(self, supplier: str | None) -> tuple[str, ...]:
        if not supplier:
            return ()
        names = self.find_suppliers(supplier) or supplier_names(supplier)
        return tuple(sorted({g for n in names for g in self.suppliers.get(n, ())}))

    def editions_in(self, source: str | None, text: str) -> tuple[str, ...]:
        """Editions of `source` named in the text and present in the index."""
        known = self.editions.get(source or "", set())
        if source == "larc":
            found = [f"{y}{(ab or '').upper()}" if ab else f"{y}-{mm}" for y, ab, mm in LARC_EDITION.findall(text)]
        elif source == "rulebook":
            found = YEAR.findall(text)
        else:
            return ()
        return tuple(sorted({e for e in found if e in known}))


def rules_route(question: str, vocab: Vocab) -> Route:
    if LARC_CUE.search(question) or vocab.editions_in("larc", question):
        source = "larc"
    elif RULEBOOK_CUE.search(question):
        source = "rulebook"
    elif REDDIT_CUE.search(question):
        source = "reddit"
    else:
        return Route(by="rules")
    supplier = next(iter(vocab.find_suppliers(question)), None) if source == "larc" else None
    return Route(source=source, editions=vocab.editions_in(source, question), supplier=supplier,
                 groups=vocab.groups_for(supplier), by="rules")


def route_cache_key(model: str, question: str) -> str:
    return hashlib.sha256(json.dumps([model, ROUTER_PROMPT_VERSION, question]).encode()).hexdigest()


class Router:
    def __init__(self, mode: str, vocab: Vocab, llm_getter=None, model: str = "gpt-4.1-mini",
                 cache: QueryCache | None = None, oracle_questions: str | Path | None = None):
        self.mode, self.vocab, self.model = mode, vocab, model
        self._llm_getter, self.cache = llm_getter, cache
        self._oracle = {}
        if mode == "oracle":
            with open(oracle_questions) as f:
                self._oracle = {q["question"]: q for q in map(json.loads, f)}

    def route(self, question: str) -> Route:
        if self.mode == "none":
            return Route()
        if self.mode == "oracle":
            return self._oracle_route(question)
        rules = rules_route(question, self.vocab)
        if self.mode == "rules" or rules.source:  # rules first: an explicit cue is trusted, no LLM call
            return rules
        try:
            out, latency, cost = self._llm_route(question)
        except Exception as e:  # router failure must not fail the question: fall back to the rules
            rules.by = f"rules (llm failed: {type(e).__name__})"
            return rules
        source = out.source
        text = question + " " + " ".join(out.editions)
        editions = self.vocab.editions_in(source, text)
        supplier = (out.supplier or rules.supplier) if source == "larc" else None
        return Route(source=source, editions=editions, supplier=supplier, groups=self.vocab.groups_for(supplier),
                     by="llm", latency_s=latency, cost_usd=cost)

    def _llm_route(self, question: str) -> tuple[LLMRoute, float, float]:
        key = route_cache_key(self.model, question)
        hit = self.cache.get(key) if self.cache else None
        if hit is None:
            t0 = time.perf_counter()
            parsed, res = self._llm_getter().parse(
                [{"role": "system", "content": ROUTER_PROMPT}, {"role": "user", "content": question}],
                model=self.model, schema=LLMRoute, temperature=0.0, max_tokens=150)
            hit = {"output": parsed.model_dump(), "latency_s": res.latency_s or time.perf_counter() - t0,
                   "cost_usd": res.cost_usd}
            if self.cache:
                self.cache.put(key, hit)
        return LLMRoute(**hit["output"]), hit["latency_s"], hit["cost_usd"]

    def _oracle_route(self, question: str) -> Route:
        q = self._oracle.get(question)
        if q is None or not q.get("sources"):
            return Route(by="oracle")
        kinds = {s.split(":")[0] for s in q["sources"]}
        source = kinds.pop() if len(kinds) == 1 else "multi"
        editions = tuple(sorted({s.split(":", 1)[1] for s in q["sources"]})) if source in ("rulebook", "larc") else ()
        return Route(source=source, editions=editions, by="oracle")


def default_route_cache() -> QueryCache:
    return QueryCache(CACHE_DIR / "routes.sqlite")
