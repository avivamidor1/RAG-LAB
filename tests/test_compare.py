from rag_lab.eval.compare import INF, crossing, fmt_rank, outcome


def test_outcome_by_first_evidence_rank():
    assert outcome(7, 2) == "win"
    assert outcome(2, 7) == "loss"
    assert outcome(INF, INF) == "same"
    assert outcome(INF, 14) == "win"


def test_crossing_the_top_k():
    assert crossing(7, 3, k=5) == "entered"
    assert crossing(INF, 5, k=5) == "entered"
    assert crossing(5, 6, k=5) == "left"
    assert crossing(2, 4, k=5) is None  # better, but was already in the top-k
    assert crossing(14, 8, k=5) is None  # better, but still outside


def test_fmt_rank():
    assert fmt_rank(INF) == ">20" and fmt_rank(3) == "3"
