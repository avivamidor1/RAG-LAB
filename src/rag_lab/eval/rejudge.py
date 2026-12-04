"""Re-grade a saved run with another judge model (and the deterministic rules), then
measure agreement with hand grades. No new answers are generated: same answers, new grader.

  uv run python -m rag_lab.eval.rejudge results/phase1_baseline/baseline-full-r1 --judge-model gpt-4.1

Needs the sources each answer was generated from. New runs save them (`sources_text`).
Older runs don't, so they are rebuilt by re-retrieving (retrieval is deterministic) and
checked against the chunk ids saved with the answer.

Writes <run>/rejudge_<model>_<tag>_run<N>.jsonl (tag defaults to the judge prompt version) and prints an agreement report
(also saved as the matching .md).
"""

import argparse
import importlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rag_lab.core.llm import make_llm
from rag_lab.eval.judge import JUDGE_PROMPT_VERSION, Verdict, apply_rules, judge

POINTS = {"correct": 1.0, "partial": 0.5, "wrong": 0.0}


def rebuild_sources(run_dir: Path, answers: list[dict], questions: dict) -> dict[str, str]:
    """Re-create the generator's sources block for runs saved before `sources_text` existed."""
    cfg = json.loads((run_dir / "config.json").read_text())
    phase = cfg["args"]["phase"]
    index_dir = cfg["args"].get("index_dir")
    from rag_lab.eval.registry import load_pipeline
    pipeline = load_pipeline(phase, **({"index_dir": Path(index_dir)} if index_dir not in (None, "None") else {}))
    gen = importlib.import_module(f"rag_lab.experiments.phases.{phase}.generation")  # convention: each phase has one
    top_k = pipeline.describe()["config"]["top_k"]
    out = {}
    for a in answers:
        retrieved = pipeline.retrieve(questions[a["id"]]["question"], top_k)
        ids = [r.chunk.chunk_id for r in retrieved]
        if ids != a["retrieved"]:
            raise RuntimeError(f"{a['id']}: re-retrieval gave {ids}, run saved {a['retrieved']}. "
                               "Index or config changed since the run; can't rebuild its sources.")
        out[a["id"]] = gen.build_messages(questions[a["id"]]["question"], retrieved)[-1]["content"]
    return out


def agreement(name: str, grades: dict[str, str], hand: dict[str, str]) -> tuple[str, list[str]]:
    ids = [i for i in hand if i in grades]
    agree = sum(grades[i] == hand[i] for i in ids)
    lenient = [i for i in ids if POINTS[grades[i]] > POINTS[hand[i]]]
    strict = [i for i in ids if POINTS[grades[i]] < POINTS[hand[i]]]
    score = sum(POINTS[grades[i]] for i in ids) / len(ids)
    row = (f"| {name} | {100 * score:.0f}% | {agree}/{len(ids)} | "
           f"{', '.join(lenient) or '–'} | {', '.join(strict) or '–'} |")
    return row, lenient + strict


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--judge-model", default="gpt-4.1")
    ap.add_argument("--run", type=int, default=1)
    ap.add_argument("--hand", type=Path, help="default: <run_dir>/hand_grades.jsonl")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--fake-llm", action="store_true")
    ap.add_argument("--tag", default=JUDGE_PROMPT_VERSION,
                    help="suffix for the output files, so re-judges with different prompts don't overwrite "
                         "each other (default: the judge prompt version)")
    ap.add_argument("--reuse", action="store_true",
                    help="don't call the judge: reuse the saved rejudge file (e.g. after editing hand grades)")
    args = ap.parse_args()

    cfg = json.loads((args.run_dir / "config.json").read_text())
    questions = {q["id"]: q for q in map(json.loads, open(cfg["args"]["questions"]))}
    answers = [json.loads(l) for l in open(args.run_dir / f"answers_run{args.run}.jsonl")]
    stem = f"rejudge_{args.judge_model}_{args.tag}_run{args.run}" if args.tag else f"rejudge_{args.judge_model}_run{args.run}"
    if args.reuse:
        regraded = [json.loads(l) for l in open(args.run_dir / f"{stem}.jsonl")]
    elif all("sources_text" in a for a in answers):
        sources = {a["id"]: a["sources_text"] for a in answers}
    else:
        sources = rebuild_sources(args.run_dir, answers, questions)

    if not args.reuse:
        regraded = regrade(answers, questions, sources, args)
        with open(args.run_dir / f"{stem}.jsonl", "w") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in regraded)
    report(args, answers, questions, regraded, stem)


def regrade(answers, questions, sources, args) -> list[dict]:
    llm = make_llm(fake=args.fake_llm)

    def grade(a: dict) -> dict:
        q = questions[a["id"]]
        llm_v, res = judge(llm, q, a["answer"], sources[a["id"]], model=args.judge_model)
        final, rule = apply_rules(q, a["answer"], llm_v)
        return {"id": a["id"], "verdict": final.model_dump(), "llm_correctness": llm_v.correctness,
                "rule": rule, "judge": {"model": res.model, "prompt": JUDGE_PROMPT_VERSION, "cost": res.cost_usd}}

    with ThreadPoolExecutor(args.workers) as pool:
        return list(pool.map(grade, answers))


def report(args, answers, questions, regraded, stem) -> None:

    # Original judge's grade: before rules if the run predates them.
    orig_llm = {a["id"]: a.get("llm_correctness", a["verdict"]["correctness"]) for a in answers}
    orig_rules = {a["id"]: apply_rules(questions[a["id"]], a["answer"],
                                       Verdict(**{**a["verdict"], "correctness": orig_llm[a["id"]]}))[0].correctness
                  for a in answers}
    new_llm = {r["id"]: r["llm_correctness"] for r in regraded}
    new_rules = {r["id"]: r["verdict"]["correctness"] for r in regraded}
    orig_model = answers[0]["judge"]["model"]

    hand_path = args.hand or args.run_dir / "hand_grades.jsonl"
    lines = [f"# Re-judge: {args.run_dir.name} run {args.run} with {args.judge_model}, prompt {JUDGE_PROMPT_VERSION}", "",
             f"Cost: ${sum(r['judge']['cost'] for r in regraded):.3f}. "
             f"Rule overrides: {', '.join(r['id'] for r in regraded if r['rule']) or 'none'}", ""]
    if hand_path.exists():
        hand = {g["id"]: g["correctness"] for g in map(json.loads, open(hand_path))}
        lines += [f"Agreement with hand grades (`{hand_path.name}`, hand score "
                  f"{100 * sum(POINTS[g] for g in hand.values()) / len(hand):.0f}%):", "",
                  "| judge | score | agrees | more lenient than hand | stricter than hand |", "|---|---|---|---|---|"]
        disagreements = set()
        for name, grades in ((f"{orig_model} (original)", orig_llm), (f"{orig_model} + rules", orig_rules),
                             (args.judge_model, new_llm), (f"{args.judge_model} + rules", new_rules)):
            row, dis = agreement(name, grades, hand)
            lines.append(row)
            if name == f"{args.judge_model} + rules":
                disagreements = set(dis)
        lines += ["", f"### Where {args.judge_model} + rules disagrees with the hand grade", ""]
        by_id = {r["id"]: r for r in regraded}
        for i in sorted(disagreements):
            r = by_id[i]
            lines.append(f"- **{i}** hand={hand[i]}, judge={r['verdict']['correctness']}: {r['verdict']['explanation']}")
        if not disagreements:
            lines.append("- none")
    for dim in ("faithfulness", "citations"):
        c = Counter(r["verdict"][dim] for r in regraded)
        lines.append(f"\n{args.judge_model} {dim}: " + ", ".join(f"{k} {v}" for k, v in c.most_common()))
    text = "\n".join(lines) + "\n"
    (args.run_dir / f"{stem}.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
