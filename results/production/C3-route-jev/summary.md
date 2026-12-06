# C3: Jev-routed filters (threshold 0.9, prompt v1) vs same-day C1, spend $0.00393

| run | hit@5 | MRR | off-source chunks / q in top 5 |
|---|---|---|---|
| C1 (same day) | 86.36% | 0.6946 | 0.41 |
| Jev ≥ 0.9 | 78.41% | 0.6477 | 0.55 |

- Ranks vs C1 (questions with evidence): 6 better, 8 worse, sign test p=0.79
- hit@5 lost: ['q23', 'q24', 'n14', 'n32', 'n39', 'n44', 'n56', 'n58']; gained: ['q13']
- Filters applied: 83/92 (72 right source, 11 wrong or multi-source); with an edition: 23; unfiltered: 9
- Jev latency p50 209 ms (uncached calls: 92)

**H8 criteria:** hit@5 ≥ 86.36%: False; MRR ≥ 0.7146: False; fewer off-source: False → **H8 fails**

| id | type | gold source | route | filters | P(source) | C1 rank | Jev rank |
|---|---|---|---|---|---|---|---|
| q01 | rule_lookup | rulebook | right | {"source": "rulebook", "edition": "2026"} | rulebook 1.00 | 1 | 1 |
| q02 | rule_lookup | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | 1 | 1 |
| q03 | version_comparison | rulebook | right | {"source": "rulebook"} | rulebook 0.94 | 3 | 3 |
| q04 | equipment_table | larc | right | {"source": "larc", "edition": "2026-04"} | larc 1.00 | 1 | 1 |
| q05 | equipment_table | larc | right | {"source": "larc", "edition": "2026-04"} | larc 0.99 | 1 | 1 |
| q06 | player_fact | wikipedia | right | {"source": "wikipedia"} | wikipedia 1.00 | 1 | 1 |
| q07 | tournament_history | wikipedia | right | {"source": "wikipedia"} | wikipedia 1.00 | 1 | 1 |
| q08 | multi_document | wikipedia | right | {"source": "wikipedia"} | wikipedia 1.00 | >20 | >20 |
| q09 | community_opinion | reddit | right | {"source": "reddit"} | reddit 1.00 | 1 | 1 |
| q10 | partial_answer | reddit | wrong | {"source": "wikipedia"} | wikipedia 1.00 | >20 | >20 |
| q11 | version_diff | rulebook | right | {"source": "rulebook"} | rulebook 0.96 | 1 | 1 |
| q12 | version_diff | rulebook | right | {"source": "rulebook", "edition": "2020"} | rulebook 1.00 | 1 | 1 |
| q13 | paraphrase | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | >20 | 3 |
| q14 | rule_lookup | rulebook | right | {"source": "rulebook", "edition": "2026"} | rulebook 1.00 | 1 | 1 |
| q15 | rule_lookup | rulebook | right | {"source": "rulebook", "edition": "2026"} | rulebook 1.00 | 1 | 1 |
| q16 | larc_temporal | larc | right | {"source": "larc", "edition": "2018B"} | larc 1.00 | 1 | 1 |
| q17 | larc_temporal | larc | right | {"source": "larc", "edition": "2018B"} | larc 1.00 | 1 | 1 |
| q18 | larc_temporal | larc | unfiltered | – | larc 0.76 | 1 | 1 |
| q19 | community_advice | reddit | right | {"source": "reddit"} | reddit 0.92 | 1 | 1 |
| q20 | community_advice | reddit | unfiltered | – | rulebook 0.65 | 1 | 1 |
| q21 | community_advice | reddit | right | {"source": "reddit"} | reddit 1.00 | 1 | 1 |
| q22 | community_advice | reddit | right | {"source": "reddit"} | reddit 1.00 | 1 | 1 |
| q23 | community_fact | reddit | wrong | {"source": "wikipedia"} | wikipedia 1.00 | 2 | >20 |
| q24 | community_fact | reddit | wrong | {"source": "wikipedia"} | wikipedia 0.98 | 1 | >20 |
| q25 | player_fact | wikipedia | right | {"source": "wikipedia"} | wikipedia 0.97 | 1 | 1 |
| q26 | player_fact | wikipedia | right | {"source": "wikipedia"} | wikipedia 0.98 | 1 | 1 |
| q27 | player_fact | wikipedia | right | {"source": "wikipedia"} | wikipedia 1.00 | 1 | 1 |
| q28 | multi_document | wikipedia | right | {"source": "wikipedia"} | wikipedia 0.98 | 2 | 2 |
| q29 | false_premise | reddit | wrong | {"source": "wikipedia"} | wikipedia 0.99 | >20 | >20 |
| q30 | unanswerable | larc | right | {"source": "larc"} | larc 0.99 | >20 | >20 |
| n01 | paraphrase | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | 4 | 4 |
| n02 | rule_lookup | rulebook | right | {"source": "rulebook", "edition": "2024"} | rulebook 1.00 | 2 | 2 |
| n03 | rule_lookup | rulebook | right | {"source": "rulebook", "edition": "2024"} | rulebook 1.00 | 1 | 1 |
| n04 | rule_lookup | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | 1 | 1 |
| n05 | rule_lookup | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | 1 | 1 |
| n06 | version_diff | rulebook | right | {"source": "rulebook"} | rulebook 0.99 | 5 | 5 |
| n07 | rule_lookup | rulebook | right | {"source": "rulebook"} | rulebook 0.99 | 1 | 1 |
| n08 | paraphrase | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | 2 | 1 |
| n09 | paraphrase | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | 6 | 6 |
| n10 | version_diff | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | 1 | 1 |
| n11 | rule_lookup | rulebook | right | {"source": "rulebook", "edition": "2020"} | rulebook 1.00 | 1 | 1 |
| n12 | rule_lookup | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | 1 | 1 |
| n13 | rule_lookup | rulebook | right | {"source": "rulebook"} | rulebook 0.99 | 2 | 2 |
| n14 | paraphrase | rulebook | right | {"source": "rulebook"} | rulebook 1.00 | 2 | 6 |
| n15 | partial_answer | rulebook | right | {"source": "rulebook", "edition": "2022"} | rulebook 1.00 | 3 | 2 |
| n16 | false_premise | rulebook | unfiltered | – | wikipedia 0.87 | 2 | 2 |
| n17 | version_diff | larc | right | {"source": "larc", "edition": "2017A"} | larc 0.97 | 1 | 1 |
| n18 | version_diff | larc | right | {"source": "larc"} | larc 0.97 | 1 | 1 |
| n19 | equipment_table | larc | right | {"source": "larc", "edition": "2018B"} | larc 1.00 | 5 | 2 |
| n20 | supplier_level | larc | right | {"source": "larc", "edition": "2017A"} | larc 0.97 | 3 | 3 |
| n21 | version_diff | larc | right | {"source": "larc", "edition": "2017A"} | larc 0.98 | 13 | 12 |
| n22 | paraphrase | larc | unfiltered | – | rulebook 0.80 | 1 | 1 |
| n23 | supplier_level | larc | right | {"source": "larc", "edition": "2018B"} | larc 0.99 | 2 | 2 |
| n24 | equipment_table | larc | right | {"source": "larc", "edition": "2018B"} | larc 1.00 | 2 | 2 |
| n25 | version_diff | larc | right | {"source": "larc", "edition": "2018B"} | larc 0.96 | >20 | >20 |
| n26 | supplier_level | larc | right | {"source": "larc", "edition": "2016B"} | larc 0.94 | 4 | 4 |
| n27 | equipment_table | larc | right | {"source": "larc", "edition": "2018B"} | larc 1.00 | >20 | >20 |
| n28 | equipment_table | larc | right | {"source": "larc", "edition": "2026-04"} | larc 1.00 | 1 | 1 |
| n29 | partial_answer | larc | right | {"source": "larc", "edition": "2026-04"} | larc 0.99 | 1 | 1 |
| n30 | unanswerable | larc+rulebook | wrong | {"source": "rulebook"} | rulebook 0.94 | >20 | >20 |
| n31 | tournament_history | wikipedia | unfiltered | – | wikipedia 0.87 | 2 | 2 |
| n32 | rules | wikipedia | wrong | {"source": "rulebook"} | rulebook 0.99 | 2 | >20 |
| n33 | player_fact | wikipedia | right | {"source": "wikipedia"} | wikipedia 1.00 | 1 | 1 |
| n34 | paraphrase | wikipedia | right | {"source": "wikipedia"} | wikipedia 1.00 | 1 | 1 |
| n35 | tournament_history | wikipedia | right | {"source": "wikipedia"} | wikipedia 0.96 | 1 | 1 |
| n36 | tournament_history | wikipedia | right | {"source": "wikipedia"} | wikipedia 1.00 | 1 | 1 |
| n37 | tournament_history | wikipedia | right | {"source": "wikipedia"} | wikipedia 0.96 | 1 | 1 |
| n38 | false_premise | wikipedia | right | {"source": "wikipedia"} | wikipedia 1.00 | 1 | 1 |
| n39 | sport_variant | wikipedia | wrong | {"source": "rulebook"} | rulebook 0.96 | 1 | >20 |
| n40 | tournament_history | wikipedia | right | {"source": "wikipedia"} | wikipedia 0.99 | 2 | 2 |
| n41 | partial_answer | wikipedia | unfiltered | – | wikipedia 0.50 | 1 | 1 |
| n42 | multi_document | wikipedia | right | {"source": "wikipedia"} | wikipedia 0.99 | 1 | 1 |
| n43 | tournament_history | wikipedia | right | {"source": "wikipedia"} | wikipedia 0.98 | 11 | 10 |
| n44 | tournament_format | wikipedia | wrong | {"source": "rulebook"} | rulebook 0.98 | 1 | >20 |
| n45 | unanswerable | wikipedia | right | {"source": "wikipedia"} | wikipedia 0.97 | >20 | >20 |
| n46 | community_fact | reddit | unfiltered | – | wikipedia 0.38 | 1 | 1 |
| n47 | partial_answer | reddit | right | {"source": "reddit"} | reddit 1.00 | 1 | 1 |
| n48 | community_advice | reddit | right | {"source": "reddit"} | reddit 0.94 | 3 | 3 |
| n49 | community_opinion | reddit | right | {"source": "reddit"} | reddit 1.00 | >20 | >20 |
| n50 | community_fact | reddit | right | {"source": "reddit"} | reddit 0.94 | >20 | >20 |
| n51 | community_advice | reddit | right | {"source": "reddit"} | reddit 1.00 | 1 | 1 |
| n52 | community_fact | reddit | unfiltered | – | reddit 0.77 | 3 | 3 |
| n53 | community_fact | reddit | right | {"source": "reddit"} | reddit 0.91 | 1 | 1 |
| n54 | community_advice | reddit | unfiltered | – | reddit 0.49 | 1 | 1 |
| n55 | community_advice | reddit | right | {"source": "reddit"} | reddit 0.99 | 3 | 3 |
| n56 | community_fact | reddit | wrong | {"source": "wikipedia"} | wikipedia 0.93 | 5 | >20 |
| n57 | community_advice | reddit | right | {"source": "reddit"} | reddit 0.92 | 1 | 1 |
| n58 | community_fact | reddit | wrong | {"source": "wikipedia"} | wikipedia 0.93 | 1 | >20 |
| n59 | community_advice | reddit | right | {"source": "reddit"} | reddit 0.97 | 9 | 9 |
| n60 | paraphrase | reddit | right | {"source": "reddit"} | reddit 0.99 | 2 | 2 |
| n61 | false_premise | reddit | right | {"source": "reddit"} | reddit 1.00 | 4 | 4 |
| n62 | multi_document | reddit+wikipedia | wrong | {"source": "wikipedia"} | wikipedia 0.97 | >20 | >20 |
