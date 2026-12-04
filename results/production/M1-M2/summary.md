# Dialogues: 18 (contextualize prompt v1), spend $0.1236

| kind | n | raw hit@5 | contextualized hit@5 | oracle hit@5 | raw MRR | ctx MRR | oracle MRR |
|---|---|---|---|---|---|---|---|
| coreference | 6 | 67% | 83% | 100% | 0.26 | 0.83 | 0.89 |
| cross_source | 3 | 67% | 33% | 100% | 0.40 | 0.33 | 0.73 |
| ellipsis | 5 | 0% | 100% | 100% | 0.00 | 0.84 | 0.84 |
| topic_switch | 4 | 75% | 75% | 75% | 0.62 | 0.62 | 0.62 |
| dependent (all but topic switch) | 14 | 43% | 79% | 100% | 0.20 | 0.73 | 0.84 |
| all | 18 | 50% | 78% | 94% | 0.29 | 0.71 | 0.79 |

- Dependent dialogues, contextualized vs raw on hit@5: 6 wins, 1 losses, sign test p=0.12
- Contextualized vs oracle hit@5 gap (dependent): +21 points
- Topic switches: top 5 changed by the rewrite on 1/4; hit@5 lost vs oracle on 0
- Rewrites: 15/18 changed the message; latency p50 1135 ms; cost per rewrite $0.00015
- Answer top 5 = scored contextualized top 5: 18/18

## M2: answers to the last turn (judge gpt-4.1, prompt v2)

- Contextualized grounded: 72.2% on 18; dependent 67.9%; topic switch 87.5%
- Oracle (stored single-turn R1 verdicts, A1-minilm) on the same 18: 80.6%
- Faithful: contextualized 94%, oracle 100%

| dialogue | kind | ctx correctness | ctx faithful | oracle correctness |
|---|---|---|---|---|
| d01 | coreference | correct | faithful | correct |
| d02 | coreference | correct | faithful | correct |
| d03 | coreference | correct | faithful | correct |
| d04 | coreference | correct | faithful | correct |
| d05 | coreference | correct | faithful | correct |
| d06 | coreference | wrong | faithful | wrong |
| d07 | ellipsis | partial | faithful | partial |
| d08 | ellipsis | correct | faithful | correct |
| d09 | ellipsis | correct | faithful | correct |
| d10 | ellipsis | partial | faithful | correct |
| d11 | ellipsis | wrong | partially_faithful | partial |
| d12 | cross_source | correct | faithful | correct |
| d13 | cross_source | partial | faithful | partial |
| d14 | cross_source | wrong | faithful | correct |
| d15 | topic_switch | correct | faithful | correct |
| d16 | topic_switch | correct | faithful | correct |
| d17 | topic_switch | partial | faithful | wrong |
| d18 | topic_switch | correct | faithful | correct |

## Per dialogue

| id | kind | raw rank | ctx rank | oracle rank | rewrite |
|---|---|---|---|---|---|
| d01 | coreference | 3 | 1 | 1 | According to the 2026 ITTF Statutes, how high must the server project the ball when serving? |
| d02 | coreference | >20 | 1 | 1 | Was the andro Rasanter R47 on the ITTF List of Authorised Racket Coverings 2018B, and what is its pimple type? |
| d03 | coreference | 2 | 1 | 1 | How many World Championship titles did Ichiro Ogimura win, and which diplomatic and team events was he involved in? |
| d04 | coreference | 2 | 1 | 1 | In which two Paralympic sports did Jaume Llambi represent Spain, and in which years? |
| d05 | coreference | 4 | 1 | 1 | What first did Harmeet Desai achieve for his home state of Gujarat when he won the national table tennis title? |
| d06 | coreference | >20 | >20 | 3 | What pimple type is each of the four season rubbers in the LARC 2017A edition? |
| d07 | ellipsis | >20 | 1 | 1 | How did the maximum total thickness of a sandwich rubber, including adhesive, change in the 2026 ITTF Statutes compared with the 2020 ITTF Handbook? |
| d08 | ellipsis | 17 | 1 | 1 | Is Hexer Pips 44 listed as inverted or pips-out in LARC 2018B? |
| d09 | ellipsis | >20 | 1 | 1 | Was the Yasaka Marvelous rubber still authorized in the LARC 2017A edition, and until when? |
| d10 | ellipsis | >20 | 1 | 1 | Was the Xiom Vega LPO classified as Long pips in LARC 2016B? |
| d11 | ellipsis | >20 | 5 | 5 | Was the rule about players or pairs receiving a half-size replica of the World Championships trophy as a permanent possession the same in the 2025 ITTF Handbook? |
| d12 | cross_source | 1 | 1 | 1 | Are carbon blades like the Timo Boll ALC legal under the 2026 ITTF Statutes, and what are the requirements for how much of the blade must be natural wood and the allowable thickness of the carbon layer? |
| d13 | cross_source | >20 | >20 | 1 | What kind of venue hosted the table tennis events at the 2018 Commonwealth Games, and how many spectators could it seat? |
| d14 | cross_source | 5 | >20 | 5 | In Truls Möregårdh's Paris 2024 semi-final against Hugo Calderano, how far behind was he in the first game, and how did that game end? |
| d15 | topic_switch | 1 | 1 | 1 | What are the time limits for bringing a claim before the ITTF Tribunal? |
| d16 | topic_switch | 1 | 1 | 1 | Who won the mixed doubles at the 1948 World Table Tennis Championships, and what was the final score? |
| d17 | topic_switch | >20 | >20 | >20 | What is the biggest downside of Donic Bluegrip C2 according to someone who plays it? |
| d18 | topic_switch | 2 | 2 | 2 | Is there any maximum weight or size for a table tennis bat under the ITTF Laws? |
