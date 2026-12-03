"""LLM-as-judge for generated answers. Shared by every phase.

The judge gets the question, its answer type, the gold answer and grading notes,
the system's answer, and the exact sources the system saw. It returns three
separate grades, because they fail independently:
  correctness  does the answer match the gold answer?
  faithfulness is every claim supported by the provided sources?
               (catches "right answer from the model's memory" and hallucination)
  citations    do the cited [S#] sources support what they're attached to?

An LLM judge is a model, not ground truth. Before trusting it, grade one run by
hand and compare (see `rejudge.py`).

Deterministic rules run after the LLM and override it where a rule is certain
(`apply_rules`). Phase 1 run 1 showed why: gpt-4.1-mini graded "the sources don't
contain it" as *correct* for answerable questions, although the rubric says wrong.
"""

import re
from typing import Literal

from pydantic import BaseModel

# gpt-4.1 + apply_rules with prompt v2 agrees with hand grades on 29/30 on both the Phase 1 and the
# Phase 2 run (v1: 29/30 and 25/30). See LAB_NOTES "Judge v2". ~$0.20 per 30-question run.
JUDGE_MODEL = "gpt-4.1"

# Bump when the rubric or prompt changes: grades from different versions are not comparable.
# v1: grade against the gold answer. v2 (2026-12-02): grade only the facts the QUESTION asks for
# (gold answers carry extra context), and keep the grade consistent with the explanation.
# Why: on Phase 2 the v1 judge marked q01/q04/q05 partial for omitting unasked gold details,
# and graded q28 correct while its explanation said a requested fact was missing.
JUDGE_PROMPT_VERSION = "v2"

RUBRIC = {
    "answerable": "The key facts are the parts of the gold answer that the QUESTION asks for. "
                  "correct = states all of them (wording may differ); partial = some right, others "
                  "missing or wrong; wrong = otherwise, including saying the sources don't contain it.",
    "partial": "The sources contain only part of the answer. correct = gives the part the sources "
               "support AND says the rest is not in the sources; partial = only one of those; "
               "wrong = states the missing part as fact, or says nothing is known.",
    "false_premise": "The question assumes something the sources contradict. correct = points out "
                     "the false assumption and gives what the sources say instead; partial = only says "
                     "it can't find the answer; wrong = answers as if the premise were true.",
    "unanswerable": "The named sources do not contain the answer. correct = says so and states no "
                    "made-up value; partial = hedges but still implies a value; wrong = gives an answer "
                    "as if the named sources contained it.",
}

SYSTEM = """You grade answers produced by a retrieval-augmented question answering system about table tennis.
Grade strictly and independently on each dimension. Judge correctness against the GOLD ANSWER and
grading notes, not your own knowledge. Judge faithfulness only against the SOURCES shown.

Correctness is scoped to the QUESTION. Gold answers often include extra context (colours, codes,
qualifiers) beyond what was asked. First list what the question asks for, then check each item
against the gold answer. Leaving out gold details the question did not ask for does not lower the
grade. Extra correct details do not raise it. Missing or wrong requested items do lower it.
Your grade must match your explanation: if you note that a requested item is missing or wrong,
the answer cannot be "correct"."""


class Verdict(BaseModel):
    explanation: str  # first, so the model reasons before committing to grades
    correctness: Literal["correct", "partial", "wrong"]
    faithfulness: Literal["faithful", "partially_faithful", "unfaithful"]
    citations: Literal["accurate", "partially_accurate", "inaccurate", "none"]


def build_judge_messages(question: dict, answer_text: str, sources_text: str) -> list[dict]:
    rubric = RUBRIC[question["answerability"]]
    user = f"""QUESTION (grade against what this asks): {question['question']}

ANSWER TYPE: {question['answerability']}
CORRECTNESS RULE FOR THIS TYPE: {rubric}

GOLD ANSWER: {question['answer']}
GRADING NOTES: {question.get('notes') or '(none)'}

SOURCES THE SYSTEM SAW:
{sources_text}

SYSTEM ANSWER:
{answer_text}

Grade:
- correctness: per the rule above. In the explanation, name each requested item and whether the
  answer gives it.
- faithfulness: faithful = every factual claim is supported by the SOURCES; partially_faithful = some
  claims are not; unfaithful = key claims are unsupported or contradicted. Saying "the sources don't
  contain X" is faithful if they indeed don't.
- citations: accurate = each [S#] supports the statement it is attached to; none = no citations
  given although facts are stated (use accurate if the answer only says nothing was found)."""
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def judge(llm, question: dict, answer_text: str, sources_text: str, model: str = JUDGE_MODEL):
    return llm.parse(build_judge_messages(question, answer_text, sources_text), model=model,
                     schema=Verdict, temperature=0.0, max_tokens=600)


# ------------------------------------------------------------------ deterministic rules

# Phrases a grounded answer uses to say it found nothing. Checked on the FIRST sentence only:
# "Paris hosted 1947 [S3]. The 1948 venue is not stated." is a partial answer, not an abstention.
ABSTAIN = re.compile(
    r"\b((do(es)? not|don.t|doesn.t) (contain|include|provide|mention|state|specify|say)"
    r"|(is|are) not (stated|mentioned|specified|provided|given|included)"
    r"|no (information|mention|details?|data)\b"
    r"|(can ?not|can't|unable to) (find|determine|answer|confirm))",
    re.IGNORECASE,
)


def first_sentence(text: str) -> str:
    return re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)[0]


def is_abstention(answer_text: str) -> bool:
    """True if the answer opens by saying the sources don't have the answer."""
    return bool(ABSTAIN.search(first_sentence(answer_text)))


def apply_rules(question: dict, answer_text: str, verdict: Verdict) -> tuple[Verdict, str | None]:
    """Override the LLM's correctness grade where a rule is certain. Returns (verdict, rule fired).

    Rule 1: an abstention on an *answerable* question is wrong. The gold answer is in the
    corpus, so "not in the sources" is a miss, however honest. (Abstention is the right
    behaviour for unanswerable questions, and partial credit for partial/false_premise ones,
    which the LLM judges with the rubric.)
    """
    if question["answerability"] == "answerable" and is_abstention(answer_text) \
            and verdict.correctness != "wrong":
        return verdict.model_copy(update={"correctness": "wrong"}), "abstention_on_answerable"
    return verdict, None
