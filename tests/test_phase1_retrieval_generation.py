import numpy as np
import pytest

from rag_lab.core.types import Chunk, RetrievedChunk
from rag_lab.experiments.phases.phase1_baseline.generation import build_messages, parse_citations, source_header
from rag_lab.experiments.phases.phase1_baseline.retrieval import DenseIndex


def chunk(i, source="wikipedia", **meta):
    return Chunk(chunk_id=f"d{i}#c0", doc_id=f"d{i}", source=source, title=f"Title {i}",
                 text=f"text {i}", char_start=0, char_end=6, n_tokens=2, metadata=meta)


@pytest.fixture
def index():
    vecs = np.array([[1, 0], [0.6, 0.8], [0, 1], [-1, 0]], dtype=np.float32)
    return DenseIndex(vecs, [chunk(i) for i in range(4)])


def test_search_orders_by_cosine(index):
    res = index.search(np.array([1, 0], np.float32), k=3)
    assert [r.chunk.chunk_id for r in res] == ["d0#c0", "d1#c0", "d2#c0"]
    assert [r.rank for r in res] == [1, 2, 3]
    assert res[0].score == pytest.approx(1.0) and res[1].score == pytest.approx(0.6)


def test_search_k_larger_than_index(index):
    assert len(index.search(np.array([0, 1], np.float32), k=50)) == 4


def test_search_k_zero(index):
    assert index.search(np.array([0, 1], np.float32), k=0) == []


def test_index_rejects_mismatched_sizes():
    with pytest.raises(ValueError):
        DenseIndex(np.zeros((2, 3), np.float32), [chunk(0)])


def retrieved(*chunks):
    return [RetrievedChunk(rank=i + 1, score=1.0, chunk=c) for i, c in enumerate(chunks)]


def test_prompt_numbers_sources_and_ends_with_question():
    msgs = build_messages("Who won?", retrieved(chunk(0), chunk(1, source="reddit", date="2024-03-01")))
    assert msgs[0]["role"] == "system" and "only the numbered sources" in msgs[0]["content"]
    user = msgs[1]["content"]
    assert user.index("[S1] Wikipedia: Title 0") < user.index('[S2] Reddit r/tabletennis, thread "Title 1" (2024-03-01)')
    assert user.rstrip().endswith("Question: Who won?")


def test_rulebook_header_shows_edition_and_pages():
    c = chunk(0, source="rulebook", edition="2026", page_start=61, page_end=62)
    assert source_header(c) == "ITTF Handbook/Statutes 2026, p. 61-62"
    c2 = chunk(0, source="rulebook", edition="2026", page_start=61, page_end=61)
    assert source_header(c2) == "ITTF Handbook/Statutes 2026, p. 61"


@pytest.mark.parametrize("answer,cited,invalid", [
    ("Yes [S1].", ["d0#c0"], []),
    ("A [S2][S1] and B [S1, S3].", ["d1#c0", "d0#c0", "d2#c0"], []),
    ("Bad [S9] and [S0].", [], ["S9", "S0"]),
    ("No citations at all.", [], []),
    ("Year [2015] is not a citation [S2].", ["d1#c0"], []),
])
def test_parse_citations(answer, cited, invalid):
    assert parse_citations(answer, retrieved(chunk(0), chunk(1), chunk(2))) == (cited, invalid)
