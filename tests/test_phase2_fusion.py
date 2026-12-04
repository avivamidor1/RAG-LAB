import pytest

from rag_lab.experiments.phases.phase2_hybrid.fusion import minmax, rrf, weighted


def test_rrf_scores_and_order():
    fused = dict(rrf([["a", "b", "c"], ["c", "a"]], k=60))
    assert fused["a"] == pytest.approx(1 / 61 + 1 / 62)
    assert fused["c"] == pytest.approx(1 / 63 + 1 / 61)
    assert fused["b"] == pytest.approx(1 / 62)
    assert [d for d, _ in rrf([["a", "b", "c"], ["c", "a"]], k=60)] == ["a", "c", "b"]


def test_rrf_agreement_beats_a_single_top_rank():
    # x is #1 in one list only; y is #2 in both
    assert rrf([["x", "y"], ["z", "y"]])[0][0] == "y"


def test_rrf_ties_keep_first_seen_order():
    assert [d for d, _ in rrf([["a"], ["b"]])] == ["a", "b"]


def test_rrf_empty():
    assert rrf([[], []]) == []


def test_minmax():
    assert minmax({"a": 2.0, "b": 4.0, "c": 3.0}) == {"a": 0.0, "b": 1.0, "c": 0.5}
    assert minmax({"a": 7.0, "b": 7.0}) == {"a": 1.0, "b": 1.0}
    assert minmax({}) == {}


def test_weighted_fusion():
    dense = {"a": 0.9, "b": 0.8, "c": 0.7}
    bm25 = {"c": 30.0, "d": 10.0}
    fused = dict(weighted([dense, bm25], [0.5, 0.5]))
    assert fused == pytest.approx({"a": 0.5, "b": 0.25, "c": 0.5, "d": 0.0})


def test_weight_one_reproduces_the_dense_order():
    dense = {"a": 0.9, "b": 0.8, "c": 0.7}
    bm25 = {"c": 30.0, "b": 10.0}
    assert [d for d, _ in weighted([dense, bm25], [1.0, 0.0])] == ["a", "b", "c"]


def test_weighted_needs_one_weight_per_list():
    with pytest.raises(ValueError):
        weighted([{"a": 1.0}], [0.5, 0.5])
