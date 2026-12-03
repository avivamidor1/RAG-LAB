import pytest

from rag_lab.common.types import Chunk, RetrievedChunk
from rag_lab.eval.metrics import build_gold, chunk_hits_span, locate, score_question, squash_with_map

DOC = "The ITTF has 226 member\nAssociations   in the world. Later text about rubbers."


def test_squash_map_points_back_to_original():
    s, idx = squash_with_map("  Ab \n\n C")
    assert s == "ab c"
    assert [ "  Ab \n\n C"[i] for i in idx] == ["A", "b", " ", "C"]


def test_locate_ignores_line_breaks_and_case():
    [(a, b)] = locate("with 226 member associations".replace("with ", ""), DOC)
    assert DOC[a:b] == "226 member\nAssociations"


def test_locate_finds_every_occurrence_and_nothing_for_missing():
    assert len(locate("ab", "ab xx AB")) == 2
    assert locate("not there", DOC) == []


def ch(doc_id, start, end, cid=None):
    return Chunk(chunk_id=cid or f"{doc_id}#{start}", doc_id=doc_id, source="rulebook", title="t",
                 text="", char_start=start, char_end=end, n_tokens=1)


def test_chunk_hit_needs_half_the_snippet():
    span = ("d", 100, 200)
    assert chunk_hits_span(ch("d", 0, 150), span)       # 50% inside
    assert not chunk_hits_span(ch("d", 0, 149), span)   # 49%
    assert not chunk_hits_span(ch("other", 0, 500), span)


@pytest.fixture
def gold():
    q = {"id": "q", "sources": ["d1", "d2"], "evidence": ["alpha beta", "gamma", "not anywhere"]}
    docs = {"d1": {"text": "xx alpha beta xx"}, "d2": {"text": "gamma " + "y" * 50}}
    return build_gold(q, docs)


def test_build_gold_locates_spans(gold):
    assert gold.spans[0] == [("d1", 3, 13)] and gold.spans[1] == [("d2", 0, 5)]
    assert gold.spans[2] == [] and gold.located == [0, 1]


def test_score_question(gold):
    ranked = [RetrievedChunk(1, 0.9, ch("other", 0, 10)),
              RetrievedChunk(2, 0.8, ch("d2", 20, 40)),   # gold doc, no evidence
              RetrievedChunk(3, 0.7, ch("d1", 0, 16)),    # evidence 0
              RetrievedChunk(4, 0.6, ch("d2", 0, 10))]    # evidence 1
    m = score_question(ranked, gold, ks=(1, 3, 5))
    assert m["first_evidence_rank"] == 3 and m["rr@10"] == pytest.approx(1 / 3)
    assert (m["evidence_hit@1"], m["evidence_hit@3"]) == (False, True)
    assert m["evidence_recall@3"] == 0.5 and m["evidence_recall@5"] == 1.0
    assert m["doc_hit@1"] is False and m["doc_recall@3"] == 1.0


def test_question_without_located_evidence(gold):
    gold.spans = {0: []}
    m = score_question([RetrievedChunk(1, 0.9, ch("d1", 0, 16))], gold, ks=(1,))
    assert m["has_evidence"] is False and m["evidence_recall@1"] is None and m["doc_hit@1"] is True
