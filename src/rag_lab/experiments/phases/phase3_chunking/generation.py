"""Phase 3 generation: Phase 1's prompt, unchanged, except each source is introduced by its
chunk header (edition, chapter and section, supplier, thread) and LARC rows are shown in
their readable form. The prompt text and rules are identical, so answer changes come from
the chunks, not the instructions.

Phase 1 notes:

Kept generic on purpose. There is no instruction about false premises or
version conflicts, even though the eval set tests both: a baseline that is
tuned to its own test set is not a baseline. Prompt strategies are Phase 7.
"""

import re

from rag_lab.core.types import RetrievedChunk
from rag_lab.experiments.phases.phase3_chunking.structure import body_text

SYSTEM_PROMPT = """You answer questions about table tennis using only the numbered sources provided.

Rules:
1. Use only information stated in the sources. Do not add facts from your own knowledge.
2. Cite the source label for every factual statement, like [S2] or [S1][S3].
3. If the sources do not contain the answer, say that the provided sources do not contain it.
   If they contain only part of it, answer that part and say what is missing.
4. Be concise."""

SOURCE_NAMES = {
    "rulebook": "ITTF Handbook/Statutes",
    "larc": "ITTF List of Authorised Racket Coverings",
    "wikipedia": "Wikipedia",
    "reddit": "Reddit r/tabletennis",
}


def source_header(chunk) -> str:
    m = chunk.metadata
    if m.get("header"):
        pages = ""
        if "page_start" in m:
            pages = f" (p. {m['page_start']}" + (f"-{m['page_end']}" if m["page_end"] != m["page_start"] else "") + ")"
        return m["header"] + pages
    if chunk.source in ("rulebook", "larc"):
        pages = ""
        if "page_start" in m:
            pages = f", p. {m['page_start']}" + (f"-{m['page_end']}" if m["page_end"] != m["page_start"] else "")
        return f"{SOURCE_NAMES[chunk.source]} {m.get('edition', '')}{pages}"
    if chunk.source == "reddit":
        return f"{SOURCE_NAMES['reddit']}, thread \"{chunk.title}\" ({m.get('date', 'undated')})"
    return f"{SOURCE_NAMES.get(chunk.source, chunk.source)}: {chunk.title}"


def build_messages(question: str, retrieved: list[RetrievedChunk]) -> list[dict]:
    blocks = [f"[S{i}] {source_header(r.chunk)}\n{body_text(r.chunk)}" for i, r in enumerate(retrieved, 1)]
    user = "Sources:\n\n" + "\n\n---\n\n".join(blocks) + f"\n\nQuestion: {question}"
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


def parse_citations(answer: str, retrieved: list[RetrievedChunk]) -> tuple[list[str], list[str]]:
    """Map [S2], [S1, S3], [S1][S2] to chunk ids. Returns (cited chunk ids, invalid labels)."""
    cited, invalid = [], []
    for bracket in re.findall(r"\[([^\]]*S\d+[^\]]*)\]", answer):
        for n in re.findall(r"S(\d+)", bracket):
            i = int(n)
            if 1 <= i <= len(retrieved):
                cid = retrieved[i - 1].chunk.chunk_id
                if cid not in cited:
                    cited.append(cid)
            elif f"S{i}" not in invalid:
                invalid.append(f"S{i}")
    return cited, invalid
