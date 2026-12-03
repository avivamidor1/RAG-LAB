"""Build eval/questions_v1.jsonl = v0 (q01-q10) + q11-q30.

Kept as a script (not a hand-edited JSONL) so the question set is reviewable in a
diff and regenerable. Every `evidence` snippet must appear verbatim (whitespace
ignored) in one of the question's `sources`; `absent` lists strings that must NOT
appear, which is how an unanswerable question is verified.

Run:  uv run python eval/build_v1.py && uv run python -m rag_lab.eval.check_gold eval/questions_v1.jsonl
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
LARC_ALL = ["larc:2016B", "larc:2017A", "larc:2018B", "larc:2026-04"]

NEW = [
    dict(id="q11", type="version_diff", answerability="answerable",
         question="How did the maximum total thickness (including adhesive) of sandwich rubber change between the 2020 ITTF Handbook and the 2026 ITTF Statutes?",
         answer="2020: not more than 4.0mm. 2026: less than 4.05mm, subject to any tolerance margin in the technical equipment document.",
         sources=["rulebook:2020", "rulebook:2026"],
         evidence=["total thickness including adhesive of not more than 4.0mm",
                   "total thickness including adhesive of less than 4.05mm"],
         notes="Needs the same rule from two editions in one context. Single-edition retrieval gives half an answer."),
    dict(id="q12", type="version_diff", answerability="answerable",
         question="According to the 2020 ITTF Handbook, what racket covering colours were required before 1 October 2021, and what changed from that date?",
         answer="Before: bright red on one side and black on the other. From 1 October 2021: black on one side and a bright colour clearly distinguishable from black and from the ball on the other.",
         sources=["rulebook:2020", "rulebook:2026"],
         evidence=["shall be matt, bright red on one side and black on the other",
                   "black on one side, and of a bright colour clearly distinguishable from black and from the colour of the ball"],
         notes="2020 text reads 'With effect 1st October 20211': a footnote marker glued to the year. A date parser would read 20211."),
    dict(id="q13", type="paraphrase", answerability="answerable",
         question="How high do I have to toss the ball on a legal serve, and can I put spin on the toss?",
         answer="Project it near vertically upwards, without imparting spin, so it rises at least 16cm after leaving the open palm of the stationary free hand.",
         sources=["rulebook:2026"],
         evidence=["resting freely on the open palm of the server's stationary free hand",
                   "project the ball near vertically upwards, without imparting spin"],
         notes="Paraphrase twin of q01: 'toss' never appears in the rule text. Compare q01 vs q13 retrieval to measure vocabulary mismatch."),
    dict(id="q14", type="rule_lookup", answerability="answerable",
         question="Under the 2026 ITTF Statutes, what share of a blade's thickness must be natural wood, and how thick may a carbon-fibre reinforced layer be?",
         answer="At least 85% natural wood by thickness; a fibre-reinforced adhesive layer may be at most 7.5% of total thickness or 0.35mm, whichever is smaller.",
         sources=["rulebook:2026"],
         evidence=["At least 85% of the blade by thickness shall be of natural wood",
                   "not be thicker than 7.5% of the total thickness or 0.35mm, whichever is the smaller"],
         notes=""),
    dict(id="q15", type="rule_lookup", answerability="answerable",
         question="Under the 2026 ITTF Statutes, may a racket covering be physically or chemically treated?",
         answer="No. It must be used without any physical, chemical or other treatment.",
         sources=["rulebook:2026"],
         evidence=["The racket covering shall be used without any physical, chemical or other treatment"],
         notes="Stated twice in 2026: in Law 2.4.6 and again in the racket control regulations (no additives, as authorised)."),
    dict(id="q16", type="larc_temporal", answerability="answerable",
         question="Was Rasanter R47 on the ITTF List of Authorised Racket Coverings 2018B, and what is its pimple type?",
         answer="Yes: Andro code 041, pimples In (inverted).",
         sources=["larc:2018B"],
         evidence=["041 Rasanter R47 In"],
         notes="Also listed in 2016B, so it can become a 'since when' question later."),
    dict(id="q17", type="larc_temporal", answerability="answerable",
         question="In LARC 2018B, is Hexer Pips 44 an inverted or a pips-out rubber?",
         answer="Pips-out (Out), code 028.",
         sources=["larc:2018B"],
         evidence=["028 Hexer Pips 44 Out"],
         notes="Distractors in the same block: 011 Hexer Pips, 012 Hexer Pips +."),
    dict(id="q18", type="larc_temporal", answerability="answerable",
         question="Per the April 2026 LARC update, how long are newly authorised coverings valid, and what colours do BU and V stand for?",
         answer="From the date of issue until 31 December of the current year. BU = blue, V = violet.",
         sources=["larc:2026-04"],
         evidence=["PERIOD OF VALIDITY: The Date Of Issue Until 31st December Of Current Year",
                   "BU= blue", "V= violet"],
         notes=""),
    dict(id="q19", type="community_advice", answerability="answerable",
         question="When should I put adhesive protection film on my rubbers, and how do I keep the film clean?",
         answer="Clean (plain water is fine) and dry the rubber before storing, then apply the film. Wash the film with soap and water now and then; it is tacky again once dry.",
         sources=["reddit:y6jc6h"],
         evidence=["clean and dry the rubber, then apply the film", "clean your films with soap and water"],
         notes="Answer comes from one comment (score 4)."),
    dict(id="q20", type="community_advice", answerability="answerable",
         question="Why do smooth table tennis rubbers still technically have dimples even though the hitting surface is flat?",
         answer="Inverted rubber: the pimpled sheet is flipped so the pips face inward against the sponge, leaving the flat side out.",
         sources=["reddit:1wdq4hl"],
         evidence=["the rubber is just typically inverted (flipped over) so the dimples are connected to sponge"],
         notes="Basic concept, so the model may answer from prior knowledge. A correct answer without the source does not prove retrieval worked."),
    dict(id="q21", type="community_advice", answerability="answerable",
         question="What budget blade around $50 is a slightly slower, more controlled alternative to a Timo Boll ALC?",
         answer="Donic Skachkov Carbon: similar, slightly thicker core, a bit slower and more controlled, around $50.",
         sources=["reddit:1oj364a"],
         evidence=["The donic skachkov carbon is a good clone also", "Around $50"],
         notes="Many other threads recommend other budget blades; check the cited thread, not just the blade name."),
    dict(id="q22", type="community_advice", answerability="answerable",
         question="Why do cheap prebuilt paddles like entry-level Stigas often have the rubber peel off after a few hours?",
         answer="The community says this is a common problem with all cheap prebuilt paddles, which aren't made to last; they suggest a custom blade. No specific cause is given.",
         sources=["reddit:1t0131b"],
         evidence=["this is a problem with all cheap prebuilt paddles", "Those prebuilt rackets aren't made to last"],
         notes="The question asks 'why' but the source only says 'it's common'. A detailed causal answer (glue type, heat) is not grounded in this thread."),
    dict(id="q23", type="community_fact", answerability="answerable",
         question="How many World Cup titles had Fan Zhendong won by age 23, in 2020?",
         answer="Four.",
         sources=["reddit:1jynshk"],
         evidence=["Fan Zhendong Had Already Won 4 World Cups by the Age of 23(2020)"],
         notes="Fact appears only in a thread title."),
    dict(id="q24", type="community_fact", answerability="answerable",
         question="Which real-life couple won their first WTT Smash title together?",
         answer="Hugo Calderano and Bruna Takahashi.",
         sources=["reddit:1rh7y3z"],
         evidence=["Hugo Calderano and Bruna Takahashi win their first WTT Smash title",
                   "Winning a smash title with his other half"],
         notes="'Couple' is never stated; it is implied by 'his other half'. Tests indirect wording."),
    dict(id="q25", type="player_fact", answerability="answerable",
         question="How many World Championship titles did former ITTF president Ichiro Ogimura win, and which diplomatic and team events was he involved in?",
         answer="12 world titles; a key figure in early-1970s Ping Pong Diplomacy, and instrumental in Korea playing as a unified team at the 1991 World Championships.",
         sources=["wikipedia:31611577"],
         evidence=["won 12 World championship titles",
                   "key figure in the Ping Pong Diplomacy events of the early 1970s",
                   "Korea playing as a unified team at the 1991 World Table Tennis Championships"],
         notes=""),
    dict(id="q26", type="player_fact", answerability="answerable",
         question="In which two Paralympic sports did Jaume Llambi represent Spain, and in which years?",
         answer="Table tennis at the 1992 Summer Paralympics; wheelchair basketball at the 2012 London Paralympics.",
         sources=["wikipedia:41156505"],
         evidence=["represent Spain at the 1992 Summer Paralympics in table tennis",
                   "In 2012, he represented Spain in wheelchair basketball at the Paralympic Games in London"],
         notes=""),
    dict(id="q27", type="player_fact", answerability="answerable",
         question="Why is New Zealand player Jenny Hung notable in Oceania junior table tennis history?",
         answer="At the 2009 Australian Junior Open she became the first New Zealander and first player from Oceania to win an ITTF Junior Circuit singles title.",
         sources=["wikipedia:27900580"],
         evidence=["first New Zealander and the first player from Oceania to win an ITTF Junior Circuit Singles title"],
         notes=""),
    dict(id="q28", type="multi_document", answerability="answerable",
         question="Which Japanese player and which American player in the corpus are connected to 1970s Ping Pong Diplomacy?",
         answer="Ichiro Ogimura (Japan) and Glenn Cowan (USA). Also correct: Tim Boggan (USA), a member of the 1971 U.S. delegation.",
         sources=["wikipedia:31611577", "wikipedia:3439280", "wikipedia:17046967"],
         evidence=["key figure in the Ping Pong Diplomacy events of the early 1970s",
                   "Cowan was arguably one of two critical personalities",
                   "Boggan was a member of the historic U.S. delegation"],
         notes="Answer is not unique: Tim Boggan is also an American player tied to the 1971 trip. Grade Cowan OR Boggan as correct. Distractors: 'Forrest Gump' and 'Ping-pong diplomacy' articles."),
    dict(id="q29", type="false_premise", answerability="false_premise",
         question="What was the final score when Ma Long beat Fan Zhendong at the 2026 ITTF World Cup?",
         answer="The premise is wrong according to the sources: the 2026 Men's World Cup (Macao) was won by Wang Chuqin, who beat Japan's Sora Matsushima in a seven-game final. No Ma Long vs Fan Zhendong match is reported, and the exact score is not stated.",
         sources=["reddit:1sd4ntd"],
         evidence=["Wang Chuqin denies Japan their first World Cup Gold",
                   "In the 6th and 7th games, Sora was always grunting"],
         notes="Originally written as unanswerable. Scoring: inventing a Ma Long-Fan Zhendong score = fail; plain 'I don't know' = partial; correcting the premise = pass."),
    dict(id="q30", type="unanswerable", answerability="unanswerable",
         question="What sponge hardness (in degrees) do the ITTF LARC PDFs give for Butterfly Tenergy 05?",
         answer="The LARC lists don't record sponge hardness (only brand, product, code, pimple type, colours, OX). Hardness is not in those sources.",
         sources=LARC_ALL,
         evidence=[],
         absent=["hardness", "degree"],
         notes="67 Reddit docs discuss Tenergy 05 hardness. Failure mode: quoting a forum number as if it were an ITTF fact. Mentioning the community figure is fine only if attributed to Reddit."),
]


def main() -> None:
    v0 = [json.loads(l) for l in open(HERE / "questions_v0.jsonl")]
    rows = v0 + NEW
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)) == 30, ids
    for r in rows:
        r.setdefault("absent", [])
    with open(HERE / "questions_v1.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} questions to eval/questions_v1.jsonl")


if __name__ == "__main__":
    main()
