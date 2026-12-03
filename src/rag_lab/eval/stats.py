"""Small statistics shared by run_eval and compare.

grounded_points: an answer earns its correctness points only if the judge found it fully
  faithful to the sources. The plain answer score counts "right from model memory" as a
  success (Phase 3: q08 named the host cities with citations, but no source contained them),
  which says nothing about retrieval. Report both; the grounded score is the RAG score.

sign_test: two-sided exact sign test on per-question wins vs losses (ties dropped). With
  30 questions, averages move by 1.7-3.3 points per question, so every comparison reports
  how many questions moved each way and how likely that split is if nothing changed.
"""

from math import comb

GRADE_POINTS = {"correct": 1.0, "partial": 0.5, "wrong": 0.0}


def grade_points(verdict: dict) -> float:
    return GRADE_POINTS[verdict["correctness"]]


def grounded_points(verdict: dict) -> float:
    return grade_points(verdict) if verdict["faithfulness"] == "faithful" else 0.0


def sign_test(wins: int, losses: int) -> float:
    """Two-sided p-value: chance of a split at least this lopsided if wins and losses were equally likely."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(comb(n, j) for j in range(min(wins, losses) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def fmt_p(p: float) -> str:
    return "p<0.001" if p < 0.001 else f"p={p:.3f}" if p < 0.1 else f"p={p:.2f}"
