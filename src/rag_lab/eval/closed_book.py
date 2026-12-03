"""Closed-book check: what does the generator answer with NO retrieval at all?

A question the model answers correctly from memory can't show that retrieval worked:
a RAG run gets it right whether or not the evidence was found. This marks those
questions so their RAG grades are read with that in mind, and it puts a floor under
every phase: the RAG answer score has to beat the closed-book score to be worth anything.

  uv run python -m rag_lab.eval.closed_book                                   # dev set (v1)
  uv run python -m rag_lab.eval.closed_book --questions eval/holdout/questions_test.jsonl

Same generator model and temperature as the phases; graded by the same judge + rules.
Only correctness is meaningful here (there are no sources to be faithful to).
Writes results/closed_book/<questions file stem>/answers.jsonl + summary.md (~$0.15 per 30 questions).
"""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rag_lab.common.config import DEFAULT_QUESTIONS, RESULTS_ROOT
from rag_lab.common.llm import make_llm
from rag_lab.eval.judge import JUDGE_MODEL, JUDGE_PROMPT_VERSION, apply_rules, judge
from rag_lab.eval.stats import grade_points

GEN_MODEL = "gpt-4.1-mini"  # the generator every phase uses so far
SYSTEM = ("You answer questions about table tennis from your own knowledge. Answer concisely. "
          "If you don't know or aren't sure, say so instead of guessing.")
NO_SOURCES = "(closed-book run: the system was given no sources; grade correctness only)"


def build_messages(question: str) -> list[dict]:
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]


def answer_and_judge(llm, q: dict, gen_model: str, judge_model: str) -> dict:
    gen = llm.chat(build_messages(q["question"]), model=gen_model, temperature=0.0, max_tokens=500)
    llm_verdict, jres = judge(llm, q, gen.text, NO_SOURCES, model=judge_model)
    verdict, rule = apply_rules(q, gen.text, llm_verdict)
    return {"id": q["id"], "type": q["type"], "answerability": q["answerability"], "answer": gen.text,
            "correctness": verdict.correctness, "rule": rule, "explanation": verdict.explanation,
            "gen": {"model": gen.model, "cost": gen.cost_usd},
            "judge": {"model": jres.model, "prompt": JUDGE_PROMPT_VERSION, "cost": jres.cost_usd}}


def summary(rows: list[dict], questions_name: str) -> str:
    score = sum(grade_points({"correctness": r["correctness"]}) for r in rows) / len(rows)
    c = Counter(r["correctness"] for r in rows)
    cost = sum(r["gen"]["cost"] + r["judge"]["cost"] for r in rows)
    known = [r["id"] for r in rows if r["correctness"] == "correct"]
    lines = [f"# Closed-book check — {questions_name} ({len(rows)} questions, {GEN_MODEL}, no retrieval)", "",
             f"- Answer score from memory alone: **{score:.0%}** "
             f"(correct {c['correct']}, partial {c['partial']}, wrong {c['wrong']}); cost ${cost:.3f}",
             f"- Answered correctly from memory: {', '.join(known) or 'none'}. A RAG run's correct answer "
             "on these doesn't show that retrieval worked.", "",
             "| id | type | answerability | closed-book grade |", "|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['type']} | {r['answerability']} | {r['correctness']} |" for r in rows]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    ap.add_argument("--judge-model", default=JUDGE_MODEL)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--fake-llm", action="store_true")
    args = ap.parse_args()
    questions = [json.loads(line) for line in open(args.questions)]
    llm = make_llm(fake=args.fake_llm)
    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(lambda q: answer_and_judge(llm, q, GEN_MODEL, args.judge_model), questions))
    out = RESULTS_ROOT / "closed_book" / (args.questions.stem + ("-fake" if args.fake_llm else ""))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "answers.jsonl", "w") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    text = summary(rows, args.questions.name)
    (out / "summary.md").write_text(text)
    print(text + f"\nresults: {out}")


if __name__ == "__main__":
    main()
