from rag_lab.eval.compare import INF, crossing, fmt_rank, outcome


def test_outcome_by_first_evidence_rank():
    assert outcome(7, 2) == "win"
    assert outcome(2, 7) == "loss"
    assert outcome(INF, INF) == "same"
    assert outcome(INF, 14) == "win"


def test_crossing_the_top_k():
    assert crossing(7, 3, k=5) == "entered"
    assert crossing(INF, 5, k=5) == "entered"
    assert crossing(5, 6, k=5) == "left"
    assert crossing(2, 4, k=5) is None  # better, but was already in the top-k
    assert crossing(14, 8, k=5) is None  # better, but still outside


def test_fmt_rank():
    assert fmt_rank(INF) == ">20" and fmt_rank(3) == "3"


# ---------------------------------------------------------------- answer level + stats

import json

from rag_lab.eval.compare import answer_section, load_answers
from rag_lab.eval.judge import JUDGE_PROMPT_VERSION
from rag_lab.eval.stats import fmt_p, grade_points, grounded_points, sign_test


def V(c, f="faithful"):
    return {"correctness": c, "faithfulness": f}


def test_sign_test_matches_exact_binomial():
    assert sign_test(0, 0) == 1.0
    assert sign_test(4, 1) == 0.375  # 2 * (1 + 5) / 32
    assert abs(sign_test(12, 1) - 0.00342) < 1e-4
    assert sign_test(3, 3) == 1.0
    assert sign_test(1, 4) == sign_test(4, 1)  # symmetric
    assert fmt_p(0.0001) == "p<0.001" and fmt_p(0.039) == "p=0.039" and fmt_p(0.375) == "p=0.38"


def test_grounded_points_drop_unfaithful_answers():
    assert grade_points(V("correct", "unfaithful")) == 1.0
    assert grounded_points(V("correct", "unfaithful")) == 0.0  # right from memory: no credit
    assert grounded_points(V("partial", "partially_faithful")) == 0.0
    assert grounded_points(V("partial")) == 0.5


def _write(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_load_answers_prefers_current_rejudge_and_skips_stale_prompts(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    # a: own answers graded with an old prompt, plus a rejudge with the current one
    _write(a / "answers_run1.jsonl", [{"id": "q1", "verdict": V("wrong"), "judge": {"prompt": "v0"}}])
    _write(a / f"rejudge_gpt-4.1_{JUDGE_PROMPT_VERSION}_run1.jsonl", [{"id": "q1", "verdict": V("correct")}])
    got, fname = load_answers(a)
    assert got["q1"]["correctness"] == "correct" and fname.startswith("rejudge_")
    # b: only stale answers -> not comparable
    _write(b / "answers_run1.jsonl", [{"id": "q1", "verdict": V("correct"), "judge": {"prompt": "v0"}}])
    assert load_answers(b) is None


def test_answer_section_counts_moves_and_grounded_moves(tmp_path):
    ref, new = tmp_path / "ref", tmp_path / "new"
    ref.mkdir(), new.mkdir()
    cur = {"prompt": JUDGE_PROMPT_VERSION}
    _write(ref / "answers_run1.jsonl", [
        {"id": "q1", "verdict": V("wrong"), "judge": cur},
        {"id": "q2", "verdict": V("correct"), "judge": cur},
        {"id": "q3", "verdict": V("wrong"), "judge": cur}])
    _write(new / "answers_run1.jsonl", [
        {"id": "q1", "verdict": V("correct"), "judge": cur},
        {"id": "q2", "verdict": V("correct"), "judge": cur},
        {"id": "q3", "verdict": V("correct", "unfaithful"), "judge": cur}])  # memory answer
    text = "\n".join(answer_section([ref, new], ["ref", "new"]))
    row = next(line for line in text.splitlines() if line.startswith("| new"))
    assert "| 100% | 67% | 2 / 0 | p=0.50 | 1 / 0 | p=1.00 |" in row
