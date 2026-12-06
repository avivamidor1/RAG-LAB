# C4 Step 1 (dev v2, diagnostic): Jev prompt v2 + policy v2 + rulebook dedupe, spend $0.00419

- Parity (served agent top 20 = replayed v13): 85/92
- Jev source accuracy vs gold type (multi = mixed): prompt v1 77/92, prompt v2 80/92
- Filters applied 67/92: 64 right, 3 wrong or multi-source (P of wrong: [0.91, 0.95, 0.99]); with an edition: 20; dedupe on: 63

| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | hit@5 lost | hit@5 gained |
|---|---|---|---|---|---|---|
| C1 | 86.36% | 0.6946 | 0.41 | 0 / 0 (–) | – | – |
| v13 | 85.23% | 0.6905 | 0.26 | 7 / 4 (p=0.55) | q23, n04, n16 | q13, n09 |
| v13_nodedupe | 82.95% | 0.6829 | 0.26 | 5 / 4 (p=1.00) | q23, n04, n14, n16 | q13 |
| C1_dedupe | 87.50% | 0.6984 | 0.50 | 2 / 0 (p=0.50) | – | n09 |

## Named C3 questions

| id | gold | Jev v1 → v2 source (P) | v2 filter | dedupe | C1 | C3 (v1) | v13 |
|---|---|---|---|---|---|---|---|
| q23 | reddit | wikipedia 1.00 → wikipedia 0.91 | {"source": "wikipedia"} | on | 2 | >20 | >20 |
| q24 | reddit | wikipedia 0.98 → reddit 0.55 | – | on | 1 | >20 | 1 |
| n14 | rulebook | rulebook 1.00 → rulebook 1.00 | {"source": "rulebook"} | on | 2 | 6 | 3 |
| n32 | wikipedia | rulebook 0.99 → wikipedia 0.84 | – | on | 2 | >20 | 2 |
| n39 | wikipedia | rulebook 0.96 → wikipedia 0.86 | – | on | 1 | >20 | 1 |
| n44 | wikipedia | rulebook 0.98 → wikipedia 0.94 | {"source": "wikipedia"} | on | 1 | >20 | 1 |
| n56 | reddit | wikipedia 0.93 → reddit 0.98 | {"source": "reddit"} | on | 5 | >20 | 5 |
| n58 | reddit | wikipedia 0.93 → reddit 0.94 | {"source": "reddit"} | on | 1 | >20 | 1 |
| n15 | rulebook | rulebook 1.00 → wikipedia 0.69 | {"source": "rulebook", "edition": "2022"} | off | 3 | 2 | 2 |
| n19 | larc | larc 1.00 → larc 1.00 | {"source": "larc", "edition": "2018B"} | off | 5 | 2 | 2 |
| n21 | larc | larc 0.98 → larc 0.85 | {"source": "larc", "edition": "2017A"} | off | 13 | 12 | 12 |
| q13 | rulebook | rulebook 1.00 → rulebook 1.00 | {"source": "rulebook"} | on | >20 | 3 | 2 |

## Every question where v13 differs from C1, or Jev v2 is wrong

| id | type | gold | Jev v2 (P) | filter | dedupe | C1 | v13 | v13 no dedupe |
|---|---|---|---|---|---|---|---|---|
| q13 | paraphrase | rulebook | rulebook 1.00 | {"source": "rulebook"} | on | >20 | 2 | 3 |
| q20 | community_advice | reddit | rulebook 0.31 | – | on | 1 | 1 | 1 |
| q23 | community_fact | reddit | wikipedia 0.91 | {"source": "wikipedia"} | on | 2 | >20 | >20 |
| n01 | paraphrase | rulebook | rulebook 0.83 | – | on | 4 | 2 | 4 |
| n04 | rule_lookup | rulebook | wikipedia 0.95 | {"source": "wikipedia"} | on | 1 | >20 | >20 |
| n06 | version_diff | rulebook | wikipedia 0.40 | – | off | 5 | 5 | 5 |
| n08 | paraphrase | rulebook | rulebook 1.00 | {"source": "rulebook"} | on | 2 | 1 | 1 |
| n09 | paraphrase | rulebook | rulebook 0.84 | – | on | 6 | 4 | 6 |
| n13 | rule_lookup | rulebook | wikipedia 0.49 | – | on | 2 | 2 | 2 |
| n14 | paraphrase | rulebook | rulebook 1.00 | {"source": "rulebook"} | on | 2 | 3 | 6 |
| n15 | partial_answer | rulebook | wikipedia 0.69 | {"source": "rulebook", "edition": "2022"} | off | 3 | 2 | 2 |
| n16 | false_premise | rulebook | wikipedia 0.99 | {"source": "wikipedia"} | on | 2 | >20 | >20 |
| n19 | equipment_table | larc | larc 1.00 | {"source": "larc", "edition": "2018B"} | off | 5 | 2 | 2 |
| n21 | version_diff | larc | larc 0.85 | {"source": "larc", "edition": "2017A"} | off | 13 | 12 | 12 |
| n22 | paraphrase | larc | rulebook 0.68 | – | on | 1 | 1 | 1 |
| n30 | unanswerable | mixed | rulebook 0.74 | – | on | >20 | >20 | >20 |
| n36 | tournament_history | wikipedia | reddit 0.88 | – | on | 1 | 1 | 1 |
| n41 | partial_answer | wikipedia | reddit 0.67 | – | on | 1 | 1 | 1 |
| n62 | multi_document | mixed | reddit 0.77 | – | on | >20 | >20 | >20 |
