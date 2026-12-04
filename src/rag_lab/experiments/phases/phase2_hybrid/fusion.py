"""Combining two ranked lists into one.

Dense and BM25 scores live on different scales (cosine ~0.6-0.9 vs BM25 ~0-40, and the
BM25 range changes with every query), so they can't simply be added. Two standard fixes:

RRF (reciprocal rank fusion) ignores scores and uses only ranks:
    rrf(d) = sum over lists of 1 / (k + rank(d))
Nothing to normalise or tune except k (60 is the value from the original paper).
A chunk that both retrievers rank moderately high beats one only a single retriever likes.

Weighted fusion keeps the scores, after min-max scaling each list to [0, 1]:
    score(d) = w * dense_norm(d) + (1 - w) * bm25_norm(d)     (missing from a list -> 0)
It uses *how much* better a hit is, not just its rank, but needs a tuned weight w,
and min-max depends on the candidate list's worst score.
"""

from collections.abc import Hashable, Sequence


def rrf(rankings: Sequence[Sequence[Hashable]], k: int = 60) -> list[tuple[Hashable, float]]:
    """Fuse ranked lists (best first). Returns (item, score), best first.
    Ties go to the item that appeared first (list order, then position)."""
    scores: dict[Hashable, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    order = {item: i for i, item in enumerate(scores)}  # first-seen order, for stable ties
    return sorted(scores.items(), key=lambda kv: (-kv[1], order[kv[0]]))


def minmax(scores: dict[Hashable, float]) -> dict[Hashable, float]:
    """Scale to [0, 1]. If every score is equal, all become 1.0 (all equally the best)."""
    if not scores:
        return {}
    lo, hi = min(scores.values()), max(scores.values())
    if hi == lo:
        return {d: 1.0 for d in scores}
    return {d: (s - lo) / (hi - lo) for d, s in scores.items()}


def weighted(score_lists: Sequence[dict[Hashable, float]], weights: Sequence[float]) -> list[tuple[Hashable, float]]:
    """Weighted sum of min-max-normalised scores. An item missing from a list gets 0 from it."""
    if len(score_lists) != len(weights):
        raise ValueError("one weight per score list")
    fused: dict[Hashable, float] = {}
    for scores, w in zip(score_lists, weights):
        for d, s in minmax(scores).items():
            fused[d] = fused.get(d, 0.0) + w * s
    order = {item: i for i, item in enumerate(fused)}
    return sorted(fused.items(), key=lambda kv: (-kv[1], order[kv[0]]))
