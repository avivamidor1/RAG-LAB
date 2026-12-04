import pytest

from rag_lab.experiments.phases.phase1_baseline.chunking import chunk_document, page_of, token_windows
from tests.conftest import make_doc


def test_windows_cover_everything_with_exact_overlap():
    w = token_windows(1000, size=100, overlap=20)
    assert w[0] == (0, 100) and w[-1][1] == 1000
    for (a0, a1), (b0, b1) in zip(w, w[1:]):
        assert a1 - b0 == 20  # consecutive windows share exactly `overlap` tokens
        assert b1 - b0 <= 100
    assert all(e - s <= 100 for s, e in w)


@pytest.mark.parametrize("n,expected", [(0, []), (1, [(0, 1)]), (100, [(0, 100)]), (101, [(0, 100), (80, 101)])])
def test_window_edges(n, expected):
    assert token_windows(n, size=100, overlap=20) == expected


@pytest.mark.parametrize("size,overlap", [(0, 0), (10, 10), (10, 11), (10, -1)])
def test_invalid_window_settings(size, overlap):
    with pytest.raises(ValueError):
        token_windows(50, size, overlap)


def test_short_document_is_one_chunk_with_original_text(tok):
    doc = make_doc("  Ma Long won the 2015 World Championships.  ")
    [c] = chunk_document(doc, tok, size=50, overlap=5)
    assert c.text == "Ma Long won the 2015 World Championships."  # trimmed to first/last token
    assert doc["text"][c.char_start:c.char_end] == c.text
    assert c.chunk_id == "wikipedia:1#c0" and c.n_tokens == 8


def test_chunk_text_always_matches_offsets(tok):
    text = " ".join(f"word{i}," for i in range(300))  # 600 tokens incl. commas
    chunks = chunk_document(make_doc(text), tok, size=64, overlap=8)
    assert len(chunks) == len(token_windows(600, 64, 8))
    for c in chunks:
        assert text[c.char_start:c.char_end] == c.text
        assert c.n_tokens <= 64
    assert [c.chunk_id for c in chunks] == [f"wikipedia:1#c{i}" for i in range(len(chunks))]
    assert chunks[0].char_start == 0 and chunks[-1].char_end == len(text)


def test_empty_document_has_no_chunks(tok):
    assert chunk_document(make_doc(""), tok, size=10, overlap=2) == []


def test_pdf_pages_are_attached(tok):
    # pages start at characters 0, 30, 60
    text = "a " * 15 + "b " * 15 + "c " * 15
    doc = make_doc(text, doc_id="rulebook:2026", source="rulebook", edition="2026", year=2026,
                   page_starts=[0, 30, 60], n_pages=3)
    chunks = chunk_document(doc, tok, size=10, overlap=0)
    assert chunks[0].metadata["page_start"] == 1
    assert chunks[-1].metadata["page_end"] == 3
    assert chunks[0].metadata["edition"] == "2026"
    assert "page_starts" not in chunks[0].metadata  # big per-doc lists are not copied into chunks


def test_page_of():
    starts = [0, 100, 250]
    assert [page_of(p, starts) for p in (0, 99, 100, 249, 250, 10_000)] == [1, 1, 2, 2, 3, 3]


def test_chunks_never_start_or_end_mid_word(subtok):
    text = " ".join(["previously", "attributed", "championships", "a"] * 60)
    chunks = chunk_document(make_doc(text), subtok, size=25, overlap=6)
    for c in chunks:
        before = text[c.char_start - 1] if c.char_start else " "
        after = text[c.char_end] if c.char_end < len(text) else " "
        assert before == " " and after == " ", (c.chunk_id, c.text[:20])
        assert c.n_tokens <= 25


def test_snapped_chunks_still_cover_every_character(subtok):
    text = " ".join(["previously", "attributed", "championships", "a"] * 60)
    chunks = chunk_document(make_doc(text), subtok, size=25, overlap=6)
    covered = [False] * len(text)
    for c in chunks:
        covered[c.char_start:c.char_end] = [True] * (c.char_end - c.char_start)
    assert all(covered[i] for i, ch in enumerate(text) if ch != " ")


def test_word_longer_than_window_is_not_dropped(subtok):
    text = "x" * 90  # one 30-piece "word", window of 10: snapping would leave nothing
    chunks = chunk_document(make_doc(text), subtok, size=10, overlap=2)
    assert chunks and "".join(c.text for c in chunks).count("x") >= 90
