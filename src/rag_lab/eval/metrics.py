"""Retrieval metrics, shared by every phase. Do not change these between phases:
changing the ruler mid-experiment makes the numbers incomparable.

Relevance has two levels:
  doc-level       the chunk comes from one of the question's gold documents.
  evidence-level  the chunk contains (at least half of) a gold evidence snippet.
                  Retrieving the right rulebook but the wrong page is a doc-level
                  hit and an evidence-level miss. Evidence-level is the honest one.

Evidence snippets are located in the document text ignoring case and whitespace
differences (PDF line breaks), then mapped back to character offsets, which are
compared with each chunk's [char_start, char_end).
"""

import re
from dataclasses import dataclass, field

from rag_lab.common.types import RetrievedChunk

KS = (1, 3, 5, 10, 20)


def squash_with_map(text: str) -> tuple[str, list[int]]:
    """Lowercase, collapse whitespace runs to one space. Also return, for each
    character of the result, its index in the original text."""
    out, idx = [], []
    in_space = True  # also strips leading whitespace
    for i, ch in enumerate(text):
        if ch.isspace():
            if not in_space:
                out.append(" ")
                idx.append(i)
                in_space = True
        else:
            out.append(ch.lower())
            idx.append(i)
            in_space = False
    return "".join(out), idx


def squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def locate(snippet: str, text: str, squashed: tuple[str, list[int]] | None = None) -> list[tuple[int, int]]:
    """All occurrences of `snippet` in `text` as [start, end) original offsets."""
    s, idx = squashed or squash_with_map(text)
    needle = squash(snippet)
    spans, pos = [], s.find(needle)
    while needle and pos != -1:
        spans.append((idx[pos], idx[pos + len(needle) - 1] + 1))
        pos = s.find(needle, pos + 1)
    return spans


@dataclass
class Gold:
    qid: str
    doc_ids: set[str]
    # snippet index -> list of (doc_id, start, end); empty list = not found in any text
    spans: dict[int, list[tuple[str, int, int]]] = field(default_factory=dict)

    @property
    def located(self) -> list[int]:
        return [i for i, s in self.spans.items() if s]


def build_gold(question: dict, docs: dict[str, dict]) -> Gold:
    gold = Gold(qid=question["id"], doc_ids=set(question["sources"]))
    squashed = {d: squash_with_map(docs[d]["text"]) for d in question["sources"] if d in docs}
    for i, snippet in enumerate(question.get("evidence", [])):
        gold.spans[i] = [(d, a, b) for d in squashed for a, b in locate(snippet, docs[d]["text"], squashed[d])]
    return gold


def chunk_hits_span(chunk, span: tuple[str, int, int], min_frac: float = 0.5) -> bool:
    doc_id, a, b = span
    if chunk.doc_id != doc_id:
        return False
    overlap = min(chunk.char_end, b) - max(chunk.char_start, a)
    return overlap >= min_frac * (b - a)


def context_tokens(chunk) -> int:
    """Tokens of the chunk as the generator sees it: text (or its readable form) plus its header."""
    return chunk.n_tokens + chunk.metadata.get("header_tokens", 0)


def is_front_page(chunk) -> bool:
    return chunk.source in ("rulebook", "larc") and chunk.char_start == 0


def score_question(retrieved: list[RetrievedChunk], gold: Gold, ks=KS) -> dict:
    """Per-question metrics from a ranked list (retrieve with k >= max(ks))."""
    located = gold.located
    evidence_ranks = {}  # snippet index -> best rank
    first_doc_rank = {}  # gold doc -> best rank
    for r in retrieved:
        if r.chunk.doc_id in gold.doc_ids:
            first_doc_rank.setdefault(r.chunk.doc_id, r.rank)
        for i in located:
            if i not in evidence_ranks and any(chunk_hits_span(r.chunk, s) for s in gold.spans[i]):
                evidence_ranks[i] = r.rank
    first_ev = min(evidence_ranks.values(), default=None)
    out = {
        "has_evidence": bool(located),
        "first_evidence_rank": first_ev,
        "rr@10": (1 / first_ev) if first_ev and first_ev <= 10 else 0.0,
        "reddit_share@5": sum(r.chunk.source == "reddit" for r in retrieved[:5]) / max(1, min(5, len(retrieved))),
        # What the generator reads: smaller chunks can raise hit@5 while giving it less context.
        "context_tokens@5": sum(context_tokens(r.chunk) for r in retrieved[:5]),
        # Rulebook/LARC chunks that start at the top of the document (cover, front page, preamble):
        # the Phase 1 "hub" chunks. Comparable across chunkers because the document text is unchanged.
        "front_page@5": sum(is_front_page(r.chunk) for r in retrieved[:5]),
    }
    for k in ks:
        out[f"evidence_hit@{k}"] = first_ev is not None and first_ev <= k
        out[f"evidence_recall@{k}"] = (sum(1 for r in evidence_ranks.values() if r <= k) / len(located)) if located else None
        out[f"doc_hit@{k}"] = any(r <= k for r in first_doc_rank.values())
        out[f"doc_recall@{k}"] = sum(1 for r in first_doc_rank.values() if r <= k) / len(gold.doc_ids) if gold.doc_ids else None
    return out


def mean(values) -> float | None:
    vals = [float(v) for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None
