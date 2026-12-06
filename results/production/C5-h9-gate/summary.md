# C5 / H9 Step 2: frozen v1.3 vs C1 on blind_v3 (sha256 da59027e9ac9), Jev spend $0.00237

- 52 questions, 50 with evidence. Edition filters applied 2 (right source and edition in gold: 2); dedupe on 45
- Jev latency median 201 ms

| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | hit@5 lost | hit@5 gained |
|---|---|---|---|---|---|---|
| C1 | 82.00% | 0.6522 | 0.56 | 0 / 0 (–) | – | – |
| v13 (gated) | 82.00% | 0.6531 | 0.60 | 1 / 1 (p=1.00) | – | – |
| C1_dedupe | 82.00% | 0.6531 | 0.63 | 1 / 0 (p=1.00) | – | – |
| edition_nodedupe | 82.00% | 0.6522 | 0.52 | 0 / 0 (–) | – | – |
| v2_hard | 84.00% | 0.6936 | 0.12 | 4 / 1 (p=0.38) | – | b04 |

## Gate

- PASS: rule 1 zero hit@5 regressions
- PASS: rule 2 worse <= better
- PASS: rule 3 MRR >= C1
- PASS: rule 4 off-source <= C1 + dedupe (amended)
- PASS: rule 5 MRR > C1 or off-source < C1
- (original rule 4, off-source <= C1: FAIL; 0.60 vs 0.56)

**Verdict: PASS** (passes only under the amended rule 4)

## Questions where any variant differs from C1

| id | type | gold | edition filter | v2 filter | dedupe | C1 | v13 | C1_dedupe | edition_nodedupe | v2_hard |
|---|---|---|---|---|---|---|---|---|---|---|
| b04 | paraphrase | rulebook | – | {"source": "rulebook"} | on | 6 | 6 | 6 | 6 | 1 |
| b07 | rule_lookup | rulebook | – | {"source": "rulebook"} | on | 10 | 7 | 7 | 10 | 6 |
| b18 | larc_temporal | larc | – | {"source": "larc"} | on | 3 | 3 | 3 | 3 | 1 |
| b24 | false_premise | larc | – | {"source": "larc"} | off | 2 | 2 | 2 | 2 | 1 |
| b37 | community_opinion | reddit | – | {"source": "reddit"} | on | 19 | 20 | 19 | 19 | 20 |
