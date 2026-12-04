import math

import pytest

from rag_lab.experiments.phases.phase2_hybrid.bm25 import BM25Index, analyze_codes, analyze_simple


def test_simple_analyzer_lowercases_and_drops_stopwords():
    assert analyze_simple("The ball must rise 16cm, NOT less!") == ["ball", "must", "rise", "16cm", "not", "less"]


def test_simple_analyzer_splits_punctuated_codes():
    assert analyze_simple("code 03-066, rule 2.4.6") == ["code", "03", "066", "rule", "2", "4", "6"]


def test_codes_analyzer_keeps_codes_whole_and_splits_letter_digit_mixes():
    terms = analyze_codes("Rasanter R47 (03-066) rises 16cm per rule 2.4.6")
    for t in ("r47", "r", "47", "03-066", "03", "066", "16cm", "16", "cm", "2.4.6", "2", "4", "6"):
        assert t in terms, t


def test_codes_analyzer_lets_spaced_units_match_glued_units():
    doc = BM25Index.build(["rises at least 16cm after leaving the palm", "a 16 mm sponge"], analyzer="codes")
    simple = BM25Index.build(["rises at least 16cm after leaving the palm", "a 16 mm sponge"], analyzer="simple")
    assert doc.search("16 cm", 2)[0][0] == 0  # "16"+"cm" match the split parts of "16cm"
    assert all(i != 0 for i, _ in simple.search("16 cm", 2))  # simple: "16cm" is one opaque token


def test_scores_match_the_bm25_formula():
    texts = ["red rubber", "black rubber rubber rubber", "blade wood"]
    k1, b = 1.2, 0.75
    idx = BM25Index.build(texts, analyzer="simple", k1=k1, b=b)
    n, avgdl, df = 3, 8 / 3, 2
    idf = math.log(1 + (n - df + 0.5) / (df + 0.5))

    def bm25(tf, dl):
        return idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))

    s = idx.scores("rubber")
    assert s[0] == pytest.approx(bm25(1, 2), rel=1e-5)
    assert s[1] == pytest.approx(bm25(3, 4), rel=1e-5)
    assert s[2] == 0


def test_rare_terms_outweigh_common_ones():
    texts = ["rubber sponge"] + ["rubber"] * 8 + ["tenergy"]
    idx = BM25Index.build(texts, analyzer="simple")
    assert idx.search("rubber tenergy", 1)[0][0] == 9  # the chunk with the rare term wins


def test_term_frequency_saturates():
    # b=0 removes length effects; then w(tf) = idf * tf * (k1+1) / (tf + k1), and w(1) = idf
    k1 = 1.2
    idx = BM25Index.build(["pips " * 1, "pips " * 2, "pips " * 20], analyzer="simple", k1=k1, b=0.0)
    s1, s2, s20 = idx.scores("pips")
    assert s2 - s1 > (s20 - s2) / 18  # each extra occurrence adds less than the one before
    assert s20 < (k1 + 1) * s1  # ceiling: idf * (k1 + 1), however often the term repeats


def test_length_normalisation_only_when_b_positive():
    texts = ["pips", "pips " + "filler " * 30]
    assert BM25Index.build(texts, analyzer="simple", b=0.75).search("pips", 2)[0][0] == 0  # short wins
    s = BM25Index.build(texts, analyzer="simple", b=0.0).scores("pips")
    assert s[0] == pytest.approx(s[1])


def test_query_with_no_known_terms_returns_nothing():
    idx = BM25Index.build(["red rubber"], analyzer="simple")
    assert idx.search("zzz the", 5) == []


def test_only_matching_chunks_are_returned_and_repeats_dont_double():
    idx = BM25Index.build(["red rubber", "blade wood", "red blade"], analyzer="simple")
    hits = idx.search("rubber rubber rubber", 10)
    assert [i for i, _ in hits] == [0]
    assert hits[0][1] == pytest.approx(idx.search("rubber", 1)[0][1])


def test_save_load_roundtrip(tmp_path):
    idx = BM25Index.build(["red rubber 03-066", "blade wood", "r47 pips"], analyzer="codes", k1=1.5, b=0.5)
    idx.save(tmp_path / "bm25")
    back = BM25Index.load(tmp_path / "bm25")
    assert (back.analyzer, back.k1, back.b) == ("codes", 1.5, 0.5)
    for q in ("03-066", "R47", "blade"):
        assert back.search(q, 3) == idx.search(q, 3)
