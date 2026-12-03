"""Compare retrieval runs question by question. The first run is the reference.

  uv run python -m rag_lab.eval.compare results/phase1_baseline/baseline-retrieval \\
      results/phase2_hybrid/A-bm25-codes results/phase2_hybrid/C-rrf --out results/phase2_hybrid/compare.md

Averages hide what matters with 28 questions (one question = 3.6 points). This shows:
- per run: hit@1/@5/@20, MRR@10, and wins/losses against the reference
- a sign-test p-value for every better/worse split: how likely it is with no real change
- answer level, for runs that have judged answers (current judge prompt only): answer
  score, grounded score (faithful answers only), questions up/down vs the reference, p-values
- per question: rank of the first evidence chunk in every run, and which questions
  ENTERED (^) or LEFT (v) the top-k compared with the reference (the generator only
  sees the top-k, so those are the changes that can flip an answer)
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from rag_lab.eval.judge import JUDGE_PROMPT_VERSION
from rag_lab.eval.metrics import mean
from rag_lab.eval.stats import fmt_p, grade_points, grounded_points, sign_test

INF = float("inf")


def load_run(run_dir: Path) -> dict[str, dict]:
    return {r["id"]: r for r in map(json.loads, open(run_dir / "retrieval.jsonl"))}


def load_answers(run_dir: Path) -> tuple[dict[str, dict], str] | None:
    """{id: verdict} graded with the current judge prompt, and the file it came from; None if none.

    A rejudge file wins over the run's own answers: it is the same answers, re-graded later."""
    for f in sorted(run_dir.glob(f"rejudge_*_{JUDGE_PROMPT_VERSION}_run1.jsonl")):
        return {r["id"]: r["verdict"] for r in map(json.loads, open(f))}, f.name
    f = run_dir / "answers_run1.jsonl"
    if f.exists():
        rows = [json.loads(line) for line in open(f)]
        if all(r.get("judge", {}).get("prompt") == JUDGE_PROMPT_VERSION for r in rows):
            return {r["id"]: r["verdict"] for r in rows}, f.name
    return None


def answer_section(run_dirs: list[Path], names: list[str]) -> list[str]:
    loaded = [load_answers(d) for d in run_dirs]
    if loaded[0] is None or sum(x is not None for x in loaded) < 2:
        return []
    ref = loaded[0][0]
    lines = ["", f"### Answers (judge prompt {JUDGE_PROMPT_VERSION}; reference `{names[0]}`)", "",
             "| run | graded file | answer score | grounded score | up / down | p | grounded up / down | p |",
             "|---|---|---|---|---|---|---|---|"]
    for name, got in zip(names, loaded):
        if got is None:
            lines.append(f"| {name} | – | – | – | – | – | – | – |")
            continue
        run, fname = got
        ids = [i for i in ref if i in run]
        cells = [f"{mean(grade_points(run[i]) for i in ids):.0%}", f"{mean(grounded_points(run[i]) for i in ids):.0%}"]
        for pts in (grade_points, grounded_points):
            up = sum(pts(run[i]) > pts(ref[i]) for i in ids)
            down = sum(pts(run[i]) < pts(ref[i]) for i in ids)
            cells += [f"{up} / {down}", fmt_p(sign_test(up, down))]
        lines.append(f"| {name} | {fname} | " + " | ".join(cells) + " |")
    return lines


def first_rank(row: dict) -> float:
    r = row["metrics"]["first_evidence_rank"]
    return INF if r is None else r


def outcome(ref: float, new: float) -> str:
    """win / loss / same, by rank of the first evidence chunk (lower is better)."""
    return "same" if new == ref else "win" if new < ref else "loss"


def crossing(ref: float, new: float, k: int) -> str | None:
    """'entered' / 'left' the top-k compared with the reference, else None."""
    if ref > k >= new:
        return "entered"
    if new > k >= ref:
        return "left"
    return None


def sum_opt(values):
    """Sum, or None if any run predates the metric (older retrieval.jsonl files lack it)."""
    values = list(values)
    return None if any(v is None for v in values) else sum(values)


def fmt_opt(v, spec: str) -> str:
    return "–" if v is None else format(v, spec)


def fmt_rank(r: float) -> str:
    return ">20" if r == INF else str(int(r))


def compare(run_dirs: list[Path], k: int = 5) -> str:
    runs = [load_run(d) for d in run_dirs]
    names = [d.name for d in run_dirs]
    ref = runs[0]
    ids = [i for i, row in ref.items() if row["metrics"]["has_evidence"]]

    lines = [f"# Retrieval comparison (reference: `{names[0]}`, {len(ids)} questions with evidence, k={k})", "",
             f"| run | hit@1 | hit@{k} | hit@20 | MRR@10 | better / worse rank | p | entered / left top-{k} "
             f"| tokens in top 5 | front-page slots |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for name, run in zip(names, runs):
        m = [run[i]["metrics"] for i in ids]
        o = Counter(outcome(first_rank(ref[i]), first_rank(run[i])) for i in ids)
        c = Counter(crossing(first_rank(ref[i]), first_rank(run[i]), k) for i in ids)
        lines.append(f"| {name} | {mean(x['evidence_hit@1'] for x in m):.0%} | {mean(x[f'evidence_hit@{k}'] for x in m):.0%} "
                     f"| {mean(x['evidence_hit@20'] for x in m):.0%} | {mean(x['rr@10'] for x in m):.2f} "
                     f"| {o['win']} / {o['loss']} | {fmt_p(sign_test(o['win'], o['loss']))} | {c['entered']} / {c['left']} "
                     f"| {fmt_opt(mean(r['metrics'].get('context_tokens@5') for r in run.values()), '.0f')} "
                     f"| {fmt_opt(sum_opt(r['metrics'].get('front_page@5') for r in run.values()), 'd')} |")

    lines += answer_section(run_dirs, names)
    lines += ["", f"### First evidence rank per question (^ entered top-{k}, v left top-{k}, vs reference)", "",
              "| id | type | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
    for i in ids:
        r0 = first_rank(ref[i])
        cells = [fmt_rank(r0)]
        for run in runs[1:]:
            r = first_rank(run[i])
            mark = {"entered": " ^", "left": " v", None: ""}[crossing(r0, r, k)]
            cells.append(f"**{fmt_rank(r)}{mark}**" if mark else fmt_rank(r))
        lines.append(f"| {i} | {ref[i]['type']} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=Path, help="result dirs; the first is the reference")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    text = compare(args.runs, args.k)
    if args.out:
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
