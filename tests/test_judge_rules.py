import pytest

from rag_lab.eval.judge import Verdict, apply_rules, is_abstention


def v(correctness="correct"):
    return Verdict(explanation="x", correctness=correctness, faithfulness="faithful", citations="accurate")


@pytest.mark.parametrize("text", [
    "The provided sources do not contain information about the serve height.",
    "The sources don't contain that. [S1] is about something else.",
    "The 1948 venue is not stated in the provided sources.",
    "There is no information about Hexer Pips 44 in the sources.",
    "I cannot determine the winner from the sources.",
    "The provided sources do not mention Andro Force 6. The latest LARC is 2018 [S1].",
])
def test_abstentions_are_detected(text):
    assert is_abstention(text)


@pytest.mark.parametrize("text", [
    "The 1947 championships were held in Paris [S3]. The 1948 venue is not stated in the sources.",
    "At least 85% of the blade's thickness must be natural wood [S1].",
    "Wang Chuqin won; the sources do not give the score.",  # abstains only after answering
    "You must toss the ball at least 16 cm [S1]. Spin on the toss is not allowed [S3].",
])
def test_answers_are_not_abstentions(text):
    assert not is_abstention(text)


def test_abstention_on_answerable_is_forced_wrong():
    q = {"answerability": "answerable"}
    verdict, rule = apply_rules(q, "The sources do not contain this.", v("correct"))
    assert verdict.correctness == "wrong" and rule == "abstention_on_answerable"
    assert verdict.faithfulness == "faithful"  # other dimensions keep the LLM's grade


@pytest.mark.parametrize("answerability", ["unanswerable", "partial", "false_premise"])
def test_rule_leaves_other_answer_types_to_the_llm(answerability):
    verdict, rule = apply_rules({"answerability": answerability}, "The sources do not contain this.", v("correct"))
    assert verdict.correctness == "correct" and rule is None


def test_rule_does_not_fire_when_llm_already_said_wrong():
    _, rule = apply_rules({"answerability": "answerable"}, "The sources do not contain this.", v("wrong"))
    assert rule is None


def test_closed_book_runs_offline_and_sends_no_sources():
    from rag_lab.common.llm import FakeLLM
    from rag_lab.eval.closed_book import NO_SOURCES, answer_and_judge, build_messages, summary

    msgs = build_messages("Who won?")
    assert len(msgs) == 2 and msgs[1]["content"] == "Who won?"  # the question only: no sources block
    q = {"id": "q1", "type": "t", "answerability": "answerable", "question": "Who won?",
         "answer": "X", "notes": ""}
    row = answer_and_judge(FakeLLM(), q, "gpt-4.1-mini", "gpt-4.1")
    assert row["correctness"] in ("correct", "partial", "wrong")
    assert "Closed-book check" in summary([row], "x.jsonl") and "no sources" in NO_SOURCES
