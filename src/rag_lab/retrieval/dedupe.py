"""Collapse copies of the same rulebook section across editions (v1.3, H9).

The corpus holds 8 editions of the ITTF Handbook/Statutes, and most laws are repeated in each one.
When a question names no edition, those copies crowd the top k with the same text (n14: five
editions of "2.3 THE BALL"). Two rulebook chunks from DIFFERENT editions are copies when

  - their section header matches, minus the document title ("ITTF Statutes 2026 › ..."), and
  - their word sets overlap with Jaccard >= 0.7.

Measured on the index: different parts of one long section (same header, same edition) never reach
0.7 (0 of 9,009 pairs), and n14's 2026/2020 copies of the ball law, whose wording changed, reach 0.75.

The input is best-first (reranked); the first copy is kept, so a chunk never moves down and the
best-scoring copy survives. Non-rulebook chunks are untouched. Ranks are renumbered.
"""

import re

from rag_lab.core.types import RetrievedChunk

JACCARD = 0.7
# Without Jev (route="off"), dedupe runs unless the query names an edition, a year or a change between
# versions: there the reader may want a specific copy, or two copies side by side.
EDITION_CUE = re.compile(r"\b(20(1[6-9]|2[0-9])[AB]?|edition|editions|version|versions|changed?|changes|differ\w*|"
                         r"compared?|previous|older|newer|amend\w*|updated?)\b", re.I)
_WORD = re.compile(r"\W+")


def names_edition(query: str) -> bool:
    return bool(EDITION_CUE.search(query or ""))


def section_key(chunk) -> str:
    header = (chunk.metadata or {}).get("header", "")
    return " › ".join(part.strip().lower() for part in header.split("›")[1:])


def words(text: str) -> set[str]:
    return set(_WORD.sub(" ", text.lower()).split())


def jaccard(a: set, b: set) -> float:
    return len(a & b) / max(1, len(a | b))


def edition_of(chunk) -> str:
    return (chunk.metadata or {}).get("edition") or chunk.doc_id.split(":", 1)[-1]


def dedupe_rulebook(ranked: list[RetrievedChunk], threshold: float = JACCARD) -> tuple[list[RetrievedChunk], list[str]]:
    """(kept, collapsed chunk ids). `ranked` must be best first."""
    kept: list[RetrievedChunk] = []
    seen: dict[str, list[tuple[str, set]]] = {}  # section key -> [(edition, words)] of kept copies
    collapsed: list[str] = []
    for r in ranked:
        c = r.chunk
        if c.source != "rulebook":
            kept.append(r)
            continue
        key, ed, w = section_key(c), edition_of(c), words(c.text)
        if key and any(e != ed and jaccard(w, w2) >= threshold for e, w2 in seen.get(key, [])):
            collapsed.append(c.chunk_id)
            continue
        seen.setdefault(key, []).append((ed, w))
        kept.append(r)
    return [RetrievedChunk(rank=n + 1, score=r.score, chunk=r.chunk) for n, r in enumerate(kept)], collapsed
