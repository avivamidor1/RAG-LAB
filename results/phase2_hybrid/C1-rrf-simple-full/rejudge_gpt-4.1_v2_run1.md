# Re-judge: C1-rrf-simple-full run 1 with gpt-4.1, prompt v2

Cost: $0.213. Rule overrides: q09, q11, q12

Agreement with hand grades (`hand_grades.jsonl`, hand score 73%):

| judge | score | agrees | more lenient than hand | stricter than hand |
|---|---|---|---|---|
| gpt-4.1-2025-04-14 (original) | 78% | 22/30 | q09, q11, q12, q28 | q01, q04, q05, q27 |
| gpt-4.1-2025-04-14 + rules | 68% | 25/30 | q28 | q01, q04, q05, q27 |
| gpt-4.1 | 82% | 26/30 | q09, q11, q12 | q27 |
| gpt-4.1 + rules | 72% | 29/30 | – | q27 |

### Where gpt-4.1 + rules disagrees with the hand grade

- **q27** hand=correct, judge=partial: The question asks why Jenny Hung is notable in Oceania junior table tennis history. The gold answer specifies two key facts: (1) she became the first New Zealander and (2) the first player from Oceania to win an ITTF Junior Circuit singles title at the 2009 Australian Junior Open. The system answer only mentions that she was the first player from Oceania to win the title, omitting that she was also the first New Zealander. Therefore, only part of the requested information is provided. The claim made is fully supported by source [S1], so the answer is faithful. The citation is accurate as [S1] supports the statement it is attached to.

gpt-4.1 faithfulness: faithful 28, partially_faithful 1, unfaithful 1

gpt-4.1 citations: accurate 20, none 7, partially_accurate 2, inaccurate 1
