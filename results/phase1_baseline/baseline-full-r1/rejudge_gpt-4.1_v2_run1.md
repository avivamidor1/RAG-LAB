# Re-judge: baseline-full-r1 run 1 with gpt-4.1, prompt v2

Cost: $0.199. Rule overrides: q04, q09, q12

Agreement with hand grades (`hand_grades.jsonl`, hand score 63%):

| judge | score | agrees | more lenient than hand | stricter than hand |
|---|---|---|---|---|
| gpt-4.1-mini-2025-04-14 (original) | 93% | 19/30 | q01, q02, q04, q09, q10, q11, q12, q16, q17, q22, q29 | – |
| gpt-4.1-mini-2025-04-14 + rules | 70% | 26/30 | q02, q10, q22, q29 | – |
| gpt-4.1 | 72% | 26/30 | q04, q09, q12 | q27 |
| gpt-4.1 + rules | 62% | 29/30 | – | q27 |

### Where gpt-4.1 + rules disagrees with the hand grade

- **q27** hand=correct, judge=partial: The question asks why Jenny Hung is notable in Oceania junior table tennis history. The gold answer specifies two key facts: (1) she became the first New Zealander and (2) the first player from Oceania to win an ITTF Junior Circuit singles title at the 2009 Australian Junior Open. The system answer only mentions that she was the first player from Oceania to win the title, omitting that she was also the first New Zealander. Therefore, only one of the two requested items is present. All claims are supported by S1. The citation is accurate for the claim made.

gpt-4.1 faithfulness: faithful 28, partially_faithful 1, unfaithful 1

gpt-4.1 citations: accurate 19, none 9, partially_accurate 1, inaccurate 1
