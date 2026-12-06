# C4b: soft routing on dev v2, replayed from C4's saved Jev v2 answers (free, post-hoc)

- Boosted pools differing from the unboosted fused top 50, by multiplier: {1.1: 29, 1.15: 30, 1.25: 31}
- Soft boost used on 47 questions; edition hard filter on 20; dedupe on 63
- Unboosted fused top 50 == C1 pool as a set: 77/92 (the rest differ at the cut: RRF ties, see C4)

| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | vs C1_dedupe | hit@5 lost | hit@5 gained |
|---|---|---|---|---|---|---|---|
| C1 | 86.36% | 0.6946 | 0.41 | 0 / 0 (–) | 0 / 2 | – | – |
| C1_dedupe | 87.50% | 0.6984 | 0.50 | 2 / 0 (p=0.50) | 0 / 0 | – | n09 |
| v13 | 85.23% | 0.6905 | 0.26 | 7 / 4 (p=0.55) | 5 / 4 | q23, n04, n16 | q13, n09 |
| edition_dedupe | 87.50% | 0.7037 | 0.47 | 5 / 0 (p=0.062) | 3 / 0 | – | n09 |
| rrf_x1.10 | 87.50% | 0.7037 | 0.46 | 5 / 0 (p=0.062) | 3 / 0 | – | n09 |
| rrf_x1.15 | 87.50% | 0.7018 | 0.46 | 5 / 1 (p=0.22) | 3 / 1 | – | n09 |
| rrf_x1.25 | 87.50% | 0.7018 | 0.46 | 5 / 1 (p=0.22) | 3 / 1 | – | n09 |
| rerank_x1.10 | 87.50% | 0.7032 | 0.40 | 6 / 2 (p=0.29) | 4 / 2 | – | n09 |
| rerank_x1.15 | 86.36% | 0.7003 | 0.42 | 6 / 2 (p=0.29) | 4 / 2 | n16 | n09 |
| rerank_x1.25 | 85.23% | 0.6943 | 0.43 | 6 / 3 (p=0.51) | 4 / 3 | q23, n16 | n09 |

## Watched questions (first evidence rank, top 20)

| id | filter | C1 | C1_dedupe | v13 | edition_dedupe | rrf_x1.10 | rrf_x1.15 | rrf_x1.25 | rerank_x1.10 | rerank_x1.15 | rerank_x1.25 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| q23 | {"source": "wikipedia"} | 2 | 2 | >20 | 2 | 2 | 2 | 2 | 4 | 5 | 6 |
| n04 | {"source": "wikipedia"} | 1 | 1 | >20 | 1 | 1 | 1 | 1 | 1 | 1 | 2 |
| n16 | {"source": "wikipedia"} | 2 | 2 | >20 | 2 | 2 | 2 | 2 | 5 | 11 | 14 |
| n14 | {"source": "rulebook"} | 2 | 2 | 3 | 2 | 2 | 3 | 3 | 2 | 2 | 2 |
| q13 | {"source": "rulebook"} | >20 | >20 | 2 | >20 | >20 | >20 | >20 | >20 | >20 | >20 |
| n09 | – | 6 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |

## Every question where a soft variant differs from C1_dedupe

| id | gold | filter | C1 | C1_dedupe | v13 | edition_dedupe | rrf_x1.10 | rrf_x1.15 | rrf_x1.25 | rerank_x1.10 | rerank_x1.15 | rerank_x1.25 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| q23 | reddit | {"source": "wikipedia"} | 2 | 2 | >20 | 2 | 2 | 2 | 2 | 4 | 5 | 6 |
| n04 | rulebook | {"source": "wikipedia"} | 1 | 1 | >20 | 1 | 1 | 1 | 1 | 1 | 1 | 2 |
| n08 | rulebook | {"source": "rulebook"} | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 1 | 1 | 1 |
| n14 | rulebook | {"source": "rulebook"} | 2 | 2 | 3 | 2 | 2 | 3 | 3 | 2 | 2 | 2 |
| n15 | rulebook | {"source": "rulebook", "edition": "2022"} | 3 | 3 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| n16 | rulebook | {"source": "wikipedia"} | 2 | 2 | >20 | 2 | 2 | 2 | 2 | 5 | 11 | 14 |
| n19 | larc | {"source": "larc", "edition": "2018B"} | 5 | 5 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| n21 | larc | {"source": "larc", "edition": "2017A"} | 13 | 13 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 |
