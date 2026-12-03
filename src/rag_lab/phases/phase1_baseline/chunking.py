"""Phase 1 chunking: fixed-size token windows with overlap.

Deliberately naive. It ignores everything a human would use to split text: rule
numbers, Wikipedia sections, Reddit comment boundaries, PDF pages, table rows.
That is what Phase 3 improves on.

Windows are measured in *tokens of the embedding model's tokenizer* (not words or
characters), because the embedding model's limit is in tokens. The chunk text is
cut from the original document by character offsets, so it keeps the original
casing and whitespace, and `text[char_start:char_end]` is always the chunk.
Window edges are snapped to whole words (see `snap_to_words`).
"""

from bisect import bisect_right

from rag_lab.common.types import Chunk

KEEP_METADATA = ("edition", "year", "publisher", "date", "score", "flair", "last_edited")


def token_windows(n_tokens: int, size: int, overlap: int) -> list[tuple[int, int]]:
    """[start, end) token ranges covering 0..n_tokens. Consecutive windows share `overlap` tokens."""
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError(f"need size > 0 and 0 <= overlap < size, got size={size}, overlap={overlap}")
    if n_tokens == 0:
        return []
    stride = size - overlap
    windows = []
    start = 0
    while True:
        end = min(start + size, n_tokens)
        windows.append((start, end))
        if end == n_tokens:
            return windows
        start += stride


def snap_to_words(t0: int, t1: int, offsets: list[tuple[int, int]]) -> tuple[int, int]:
    """Shrink [t0, t1) so it neither starts nor ends inside a word.

    Subword tokenizers split words into pieces ("previously" -> "previous", "##ly").
    A window starting at "##ly" yields chunk text "ly ...", which re-tokenizes into
    MORE tokens ("l", "##y") and can push the chunk past the model limit, where the
    embedder silently truncates it. A token starts a new word when there is a gap
    (whitespace) between it and the previous token. The overlap is much longer than
    any word, so shrinking a window never leaves text uncovered. If a "word" is
    longer than the window (a long URL), the window is kept as is.
    """
    def starts_word(i: int) -> bool:
        return i == 0 or i >= len(offsets) or offsets[i][0] > offsets[i - 1][1]

    s = t0
    while s < t1 and not starts_word(s):
        s += 1
    e = t1
    while e > s and not starts_word(e):
        e -= 1
    return (s, e) if e > s else (t0, t1)


def page_of(char_pos: int, page_starts: list[int]) -> int:
    """1-based page number of a character position, given each page's start offset."""
    return max(1, bisect_right(page_starts, char_pos))


def chunk_document(doc: dict, tokenizer, size: int, overlap: int) -> list[Chunk]:
    text = doc["text"]
    enc = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
    offsets = enc["offset_mapping"]
    meta = {k: v for k, v in doc.get("metadata", {}).items() if k in KEEP_METADATA}
    page_starts = doc.get("metadata", {}).get("page_starts")

    chunks = []
    for i, window in enumerate(token_windows(len(offsets), size, overlap)):
        t0, t1 = snap_to_words(*window, offsets)
        c0, c1 = offsets[t0][0], offsets[t1 - 1][1]
        chunk_meta = dict(meta)
        if page_starts:
            chunk_meta["page_start"] = page_of(c0, page_starts)
            chunk_meta["page_end"] = page_of(max(c0, c1 - 1), page_starts)
        chunks.append(Chunk(
            chunk_id=f"{doc['doc_id']}#c{i}", doc_id=doc["doc_id"], source=doc["source"],
            title=doc["title"], text=text[c0:c1], char_start=c0, char_end=c1,
            n_tokens=t1 - t0, metadata=chunk_meta,
        ))
    return chunks
