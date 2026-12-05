# C2: contextualize v1 vs v2 on identical history, spend $0.0182

## dev-v1 (d01-d18, in-sample for v2)

| subset | n | v1 hit@5 | v2 hit@5 | oracle hit@5 | v1 MRR | v2 MRR | oracle MRR |
|---|---|---|---|---|---|---|---|
| dependent | 14 | 79% | 86% | 100% | 0.73 | 0.74 | 0.84 |
| topic switch | 4 | 75% | 75% | 75% | 0.62 | 0.62 | 0.62 |
| all | 18 | 78% | 83% | 94% | 0.71 | 0.72 | 0.79 |

- Dependent, v2 vs v1 on hit@5: +7 points; 1 wins, 0 losses, sign test p=1.00
- Topic switches: hit@5 lost by v2 vs v1 on 0/4; query changed vs the message on v1 1, v2 1
- v1 re-run = stored M1 rewrite: 15/18

| id | kind | v1 rank | v2 rank | oracle rank | v1 query | v2 query |
|---|---|---|---|---|---|---|
| d01 | coreference | 1 | 1 | 1 | According to the 2026 ITTF Statutes, how high must the server project the ball when serving? | According to the 2026 ITTF Statutes, how high must the server project the ball when starting a service? |
| d02 | coreference | 1 | 1 | 1 | Was the andro Rasanter R47 on the ITTF List of Authorised Racket Coverings 2018B, and what is its pimple type? | Was the Andro Rasanter R47 on the ITTF List of Authorised Racket Coverings 2018B, and what is its pimple type? |
| d03 | coreference | 1 | 1 | 1 | How many World Championship titles did Ichiro Ogimura win, and which diplomatic and team events was he involved in? | How many World Championship titles did Ichiro Ogimura win, and which diplomatic and team events was he involved in? |
| d04 | coreference | 1 | 1 | 1 | In which two Paralympic sports did Jaume Llambi represent Spain, and in which years? | In which two Paralympic sports did Jaume Llambi represent Spain, and in which years? |
| d05 | coreference | 1 | 1 | 1 | What first did Harmeet Desai achieve for his home state when he won the national table tennis title? | What first did Harmeet Desai achieve for his home state when he won the national title? |
| d06 | coreference | >20 | 5 | 3 | What pimple type is each of the four season rubbers in the LARC 2017A edition? | What pimple type is each of the four season rubbers from Tuttle in the LARC 2017A? |
| d07 | ellipsis | 1 | 1 | 1 | How did the maximum total thickness of a sandwich rubber, including adhesive, change in the 2026 ITTF Statutes compared with the 2020 ITTF Handbook? | How did the maximum total thickness of a sandwich rubber, including adhesive, change in the 2026 ITTF Statutes compared with the 2020 Handbook? |
| d08 | ellipsis | 1 | 1 | 1 | Is Hexer Pips 44 listed as inverted or pips-out in LARC 2018B? | Is Hexer Pips 44 listed as inverted or pips-out in LARC 2018B? |
| d09 | ellipsis | 1 | 1 | 1 | Was the Yasaka Marvelous rubber still authorised in the LARC 2017A edition, and until when? | Was the Yasaka Marvelous rubber still authorised in the LARC 2017A edition, and until when? |
| d10 | ellipsis | 1 | 1 | 1 | Was the Xiom Vega LPO classified as Long pips in LARC 2016B? | Was the Xiom Vega LPO classified as Long (long pips) in LARC 2016B? |
| d11 | ellipsis | 5 | 5 | 5 | Was the rule about receiving a half-size replica of a World Championships trophy as a permanent possession the same in the 2025 ITTF Handbook? | Was the rule about players or pairs receiving a half-size replica of the World Championships trophy as a permanent possession the same in the 2025 ITTF Handbook? |
| d12 | cross_source | 1 | 1 | 1 | Are carbon blades like the Timo Boll ALC legal under the 2026 ITTF Statutes, and what are the requirements for how much of the blade must be natural wood and the allowable thickness of the carbon layer? | Is a carbon blade like the Timo Boll ALC legal under the 2026 ITTF Statutes, and how much of it has to be natural wood and how thick may the carbon layer be? |
| d13 | cross_source | >20 | >20 | 1 | What kind of venue hosted the table tennis events at the 2018 Commonwealth Games, and how many spectators could it seat? | What kind of venue hosted the table tennis at the 2018 Commonwealth Games, and how many spectators could it seat? |
| d14 | cross_source | >20 | >20 | 5 | In Truls Möregårdh's Paris 2024 semi-final against Hugo Calderano, how far behind was he in the first game, and how did that game end? | In Truls Möregårdh's Paris 2024 semi-final against Hugo Calderano, how far behind was he in the first game, and how did that game end? |
| d15 | topic_switch | 1 | 1 | 1 | What are the time limits for bringing a claim before the ITTF Tribunal? | What are the time limits for bringing a claim before the ITTF Tribunal? |
| d16 | topic_switch | 1 | 1 | 1 | Who won the mixed doubles at the 1948 World Table Tennis Championships, and what was the final score? | Who won the mixed doubles at the 1948 World Table Tennis Championships, and what was the final score? |
| d17 | topic_switch | >20 | >20 | >20 | What is the biggest downside of Donic Bluegrip C2 according to someone who plays it? | What is the biggest downside of Donic Bluegrip C2 according to someone who plays it? |
| d18 | topic_switch | 2 | 2 | 2 | Is there any maximum weight or size for a table tennis bat under the ITTF Laws? | Is there any maximum weight or size for a table tennis bat under the ITTF Laws? |

## blind (d19-d30, decides H7)

| subset | n | v1 hit@5 | v2 hit@5 | oracle hit@5 | v1 MRR | v2 MRR | oracle MRR |
|---|---|---|---|---|---|---|---|
| dependent | 9 | 67% | 67% | 67% | 0.49 | 0.48 | 0.56 |
| topic switch | 3 | 100% | 100% | 100% | 0.83 | 0.83 | 0.83 |
| all | 12 | 75% | 75% | 75% | 0.58 | 0.57 | 0.62 |

- Dependent, v2 vs v1 on hit@5: +0 points; 0 wins, 0 losses, sign test p=1.00
- Topic switches: hit@5 lost by v2 vs v1 on 0/3; query changed vs the message on v1 2, v2 2

| id | kind | v1 rank | v2 rank | oracle rank | v1 query | v2 query |
|---|---|---|---|---|---|---|
| d19 | coreference | 1 | 1 | 1 | What is the approval code and pimple type of Andro Force 6 on the April 2026 LARC? | What is the approval code and pimple type of Andro Force 6 on the April 2026 LARC? |
| d20 | coreference | 3 | 4 | 2 | What are the LARC codes for TSP rubbers Spectol Red and Spectol Blue, and are they short pips or long pips? | What are the LARC codes for the TSP rubbers Spectol Red and Spectol Blue, and are those two short pips or long pips? |
| d21 | coreference | >20 | >20 | >20 | Is the Tibhar MX-K rubber in LARC 2018B a pimples-in rubber, and what is its code? | Is the Tibhar MX-K rubber in LARC 2018B a pimples-in rubber, and what is its code? |
| d22 | coreference | 1 | 1 | 1 | May racket coverings be physically or chemically treated under the 2026 ITTF Statutes rules? | May racket coverings be physically or chemically treated under the 2026 ITTF Statutes? |
| d23 | ellipsis | 2 | 2 | 1 | What changes were made to the racket covering colour requirements in the ITTF Handbook from 1 October 2021? | What changes were made to the racket covering colour requirements in the ITTF Handbook starting from 1 October 2021? |
| d24 | ellipsis | 1 | 1 | 1 | What is the approval code and sponge hardness of the Nittaku Royalcrown in the 2026 LARC? | What is the approval code and sponge hardness of the Nittaku Royalcrown in the 2026 LARC? |
| d25 | ellipsis | 9 | 9 | 13 | Is the Sunflex Dr. Freeze rubber already included in the 2017A edition, or only in a later edition? | Is the Sunflex Dr. Freeze rubber listed in the LARC 2017A edition, or only in a later edition? |
| d26 | cross_source | 12 | 11 | 11 | Was there anything unusual about the first game of the women's singles final at the 2016 Japan Open? | Was anything unusual about the first game of the women's singles final at the 2016 Japan Open? |
| d27 | cross_source | 2 | 2 | 2 | Which Japanese player and which American player are connected to Ping Pong Diplomacy in the 1970s? | Which Japanese player and which American player in the corpus are connected to Ping Pong Diplomacy in the 1970s? |
| d28 | topic_switch | 2 | 2 | 2 | How many World Cup titles had Fan Zhendong won by age 23, in 2020? | How many World Cup titles had Fan Zhendong won by age 23, in 2020? |
| d29 | topic_switch | 1 | 1 | 1 | Why did Paris end up hosting the 2013 World Table Tennis Championships? | Why did Paris end up hosting the 2013 World Table Tennis Championships? |
| d30 | topic_switch | 1 | 1 | 1 | Do Yinhe rubbers with 38 degrees hardness glued with DHS No. 15 need booster? | Do Yinhe rubbers with 38 degrees hardness need booster when glued with DHS No. 15? |

Rewrites: 60, mean cost $0.00017, latency p50 1019 ms
