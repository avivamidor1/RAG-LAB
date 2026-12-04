"""Evaluate any phase's pipeline on the question set. Same harness, same metrics, every phase.

  # retrieval only: free, no API key, ~1 min
  uv run python -m rag_lab.eval.run_eval --phase phase1_baseline --mode retrieval

  # retrieval + generation (gpt-4.1-mini) + judge (gpt-4.1 + rules), ~$0.20 per run
  uv run python -m rag_lab.eval.run_eval --phase phase1_baseline --mode full --runs 1

  # whole pipeline offline with a fake LLM (tests the plumbing, costs nothing)
  uv run python -m rag_lab.eval.run_eval --phase phase1_baseline --mode full --fake-llm

  # override config fields for an experiment (phases with a config_cls)
  uv run python -m rag_lab.eval.run_eval --phase phase2_hybrid --set retrieval=bm25 --set analyzer=simple

Writes results/<phase>/<run_name>/: config.json, retrieval.jsonl, answers_run<N>.jsonl, summary.md
"""

import argparse
import hashlib
import json
import statistics
import subprocess
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from rag_lab.core.paths import DEFAULT_QUESTIONS, RESULTS_ROOT, ROOT
from rag_lab.core.corpus import corpus_fingerprint, load_documents
from rag_lab.core.llm import make_llm
from rag_lab.eval.judge import JUDGE_MODEL, JUDGE_PROMPT_VERSION, apply_rules, judge
from rag_lab.eval.metrics import KS, build_gold, context_tokens, mean, score_question
from rag_lab.eval.stats import GRADE_POINTS, grounded_points
from rag_lab.eval.registry import load_pipeline


def git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout
        commit = out.stdout.strip() if out.returncode == 0 else "no-commits"
        return commit + ("+dirty" if dirty.strip() else "")
    except OSError:
        return None


def fmt(v, pct=True) -> str:
    if v is None:
        return "–"
    return f"{100 * v:.0f}%" if pct else f"{v:.2f}"


# ------------------------------------------------------------------ retrieval

def retrieval_row(pipeline, q: dict, gold) -> dict:
    t0 = time.perf_counter()
    retrieved = pipeline.retrieve(q["question"], max(KS))
    latency = time.perf_counter() - t0
    m = score_question(retrieved, gold)
    return {
        "id": q["id"], "type": q["type"], "answerability": q["answerability"], "metrics": m,
        "set": q.get("set"), "latency_s": round(latency, 4),
        # per-stage timing and query-transform output, for pipelines that report them (Phase 4+)
        "stages": dict(getattr(pipeline, "last_timing", {}) or {}),
        "top": [{"rank": r.rank, "chunk_id": r.chunk.chunk_id, "source": r.chunk.source,
                 "score": round(r.score, 4), "gold_doc": r.chunk.doc_id in gold.doc_ids,
                 "tokens": context_tokens(r.chunk), "header": r.chunk.metadata.get("header", "")}
                for r in retrieved],
    }


def eval_retrieval(pipeline, questions, golds) -> list[dict]:
    if questions:  # warm-up: model loading and caches shouldn't count against the first question
        pipeline.retrieve(questions[0]["question"], max(KS))
    return [retrieval_row(pipeline, q, golds[q["id"]]) for q in questions]


def eval_langfuse(pipeline, questions, golds, args, judge_llm=None) -> tuple[list[dict], list[dict], dict]:
    """The same per-question work as eval_retrieval (+ answer_and_judge in full mode), run as a Langfuse
    experiment over the dataset's items. Returns (retrieval rows, answer rows, timing), in file order."""
    from rag_lab.eval.langfuse_datasets import output_of, run_experiment, server_means

    by_id = {q["id"]: q for q in questions}
    rows, answers = {}, {}
    pipeline.retrieve(questions[0]["question"], max(KS))  # warm-up, as in eval_retrieval

    def task_row(qid: str, question: str) -> dict:
        q = by_id[qid]  # KeyError = a dataset item that isn't in --questions: refuse to guess
        assert q["question"] == question, f"dataset item {qid} differs from {args.questions.name}"
        rows[qid] = retrieval_row(pipeline, q, golds[qid])
        if judge_llm is not None:
            answers[qid] = answer_and_judge(pipeline, judge_llm, q, args.judge_model)
        return output_of(rows[qid], answers.get(qid))

    result, secs = run_experiment(f"{args.phase}", args.run_name, task_row, args.langfuse_dataset,
                                  description=f"run_eval --phase {args.phase} --mode {args.mode}",
                                  metadata={"phase": args.phase, "mode": args.mode, "git": git_commit()})
    missing = [q["id"] for q in questions if q["id"] not in rows]
    if missing:
        raise SystemExit(f"dataset {args.langfuse_dataset} lacks {len(missing)} questions, e.g. {missing[:3]}")
    names = ("hit_at_5", "mrr", "latency_ms", "cost_usd") + (("grounded", "faithfulness") if judge_llm else ())
    timing = {"experiment_s": round(secs, 2), "items": len(result.item_results),
              "traces": sum(bool(r.trace_id) for r in result.item_results),
              "scores_per_item": sorted({len(r.evaluations) for r in result.item_results}),
              "server_means": server_means([r.trace_id for r in result.item_results if r.trace_id], names)}
    return [rows[q["id"]] for q in questions], [answers[q["id"]] for q in questions if q["id"] in answers], timing


def percentile(values: list[float], p: float) -> float:
    v = sorted(values)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))] if v else 0.0


def stage_summary(rows: list[dict]) -> str:
    """'; rerank p50 X ms; query transform p50 Y ms (LLM, $Z total)' when the pipeline reports stages."""
    st = [r.get("stages") or {} for r in rows]
    parts = []
    for key, label in (("rerank_s", "rerank"), ("transform_s", "query transform (LLM)"),
                       ("route_s", "router (LLM)"), ("graph_overhead_s", "graph overhead")):
        vals = [s[key] for s in st if s.get(key, 0) > 0.001]  # skip stages that didn't run (no model, no LLM)
        if vals:
            parts.append(f"{label} p50 {percentile(vals, 50) * 1000:.0f} ms")
    cost = sum(s.get("transform_cost_usd", 0) for s in st)
    if cost:
        parts.append(f"query transforms ${cost:.3f}")
    route_cost = sum(s.get("route_cost_usd", 0) for s in st)
    if route_cost:
        parts.append(f"router ${route_cost:.3f}")
    return ("; " + "; ".join(parts)) if parts else ""


def retrieval_summary(rows: list[dict], top_k: int) -> str:
    ev = [r for r in rows if r["metrics"]["has_evidence"]]
    docq = [r for r in rows if r["answerability"] != "unanswerable"]
    multi = [r for r in ev if r["type"] in ("version_comparison", "version_diff", "multi_document")]
    lines = [f"## Retrieval ({len(ev)} questions with locatable evidence; "
             f"{len(rows) - len(ev)} excluded: {', '.join(r['id'] for r in rows if not r['metrics']['has_evidence'])})", ""]
    lines.append("| metric | " + " | ".join(f"@{k}" for k in KS) + " |")
    lines.append("|---|" + "---|" * len(KS))
    for name, pool in (("evidence hit rate", ev), ("evidence recall", ev), ("doc hit rate", docq), ("doc recall", docq)):
        key = name.replace(" hit rate", "_hit").replace(" recall", "_recall")
        lines.append(f"| {name} | " + " | ".join(fmt(mean(r["metrics"][f"{key}@{k}"] for r in pool)) for k in KS) + " |")
    lines += ["", f"- MRR@10 (evidence): **{fmt(mean(r['metrics']['rr@10'] for r in ev), pct=False)}**",
              f"- Reddit share of top-5 chunks: **{fmt(mean(r['metrics']['reddit_share@5'] for r in rows))}**",
              f"- Tokens the generator reads in the top 5 (mean per question): "
              f"**{mean(r['metrics'].get('context_tokens@5', 0) for r in rows):.0f}**",
              f"- Retrieval latency per question (warm, this machine): p50 "
              f"**{percentile([r['latency_s'] for r in rows], 50) * 1000:.0f} ms**, "
              f"p95 {percentile([r['latency_s'] for r in rows], 95) * 1000:.0f} ms"
              + stage_summary(rows),
              f"- Front-page chunks (rulebook/LARC cover, preamble) in the top 5: "
              f"**{sum(r['metrics'].get('front_page@5', 0) for r in rows)}** of {5 * len(rows)} slots",
              f"- Multi-document questions, evidence recall@{top_k}: "
              + ", ".join(f"{r['id']} {fmt(r['metrics'][f'evidence_recall@{top_k}'])}" for r in multi), ""]
    by_type = defaultdict(list)
    for r in ev:
        by_type[r["type"]].append(r)
    lines += [f"### Evidence hit rate by question type", "",
              f"| type | n | @1 | @{top_k} | @20 | first evidence rank per question |", "|---|---|---|---|---|---|"]
    for t, rs in sorted(by_type.items()):
        ranks = ", ".join(f"{r['id']}:{r['metrics']['first_evidence_rank'] or '>20'}" for r in rs)
        lines.append(f"| {t} | {len(rs)} | {fmt(mean(r['metrics']['evidence_hit@1'] for r in rs))} | "
                     f"{fmt(mean(r['metrics'][f'evidence_hit@{top_k}'] for r in rs))} | "
                     f"{fmt(mean(r['metrics']['evidence_hit@20'] for r in rs))} | {ranks} |")
    return "\n".join(lines)


# ------------------------------------------------------------------ generation

def answer_and_judge(pipeline, judge_llm, q: dict, judge_model: str) -> dict:
    ans = pipeline.answer(q["question"])
    sources_text = ans.messages[-1]["content"]
    llm_verdict, jres = judge(judge_llm, q, ans.text, sources_text, model=judge_model)
    verdict, rule = apply_rules(q, ans.text, llm_verdict)
    return {
        "id": q["id"], "type": q["type"], "answerability": q["answerability"],
        "answer": ans.text, "cited": ans.cited_chunk_ids, "invalid_citations": ans.invalid_citations,
        "retrieved": [r.chunk.chunk_id for r in ans.retrieved],
        "gen": {"model": ans.llm.model, "in": ans.llm.input_tokens, "out": ans.llm.output_tokens,
                "cost": ans.llm.cost_usd, "latency_s": ans.llm.latency_s},
        "verdict": verdict.model_dump(),  # final grade: LLM judge + deterministic rules
        "rule": rule, "llm_correctness": llm_verdict.correctness,
        "judge": {"model": jres.model, "prompt": JUDGE_PROMPT_VERSION, "cost": jres.cost_usd},
        "sources_text": sources_text,  # exactly what the generator saw: lets rejudge.py re-grade offline
        **({"pipeline": ans.info} if getattr(ans, "info", None) else {}),  # Phase 5+: route, grade, retries
    }


def generation_summary(runs: list[list[dict]], retrieval_rows: list[dict], top_k: int) -> str:
    scores = [mean(GRADE_POINTS[a["verdict"]["correctness"]] for a in run) for run in runs]
    grounded = [mean(grounded_points(a["verdict"]) for a in run) for run in runs]
    lines = [f"## Generation ({len(runs)} run(s) x {len(runs[0])} questions)", "",
             f"- Answer score (correct=1, partial=0.5): **{fmt(statistics.mean(scores))}** "
             f"(per run: {', '.join(fmt(s) for s in scores)})",
             f"- Grounded answer score (points only for answers the judge found fully faithful to the "
             f"sources; right-from-memory counts 0): **{fmt(statistics.mean(grounded))}**"]
    for dim in ("correctness", "faithfulness", "citations"):
        c = Counter(a["verdict"][dim] for run in runs for a in run)
        total = sum(c.values())
        lines.append(f"- {dim}: " + ", ".join(f"{k} {fmt(v / total)}" for k, v in c.most_common()))
    cost = sum(a["gen"]["cost"] + a["judge"]["cost"] + (a.get("pipeline") or {}).get("extra_cost_usd", 0)
               for run in runs for a in run)  # extra: router / rewrite / grader LLM calls (Phase 5+)
    lat = sorted(a["gen"]["latency_s"] for run in runs for a in run)
    overridden = [a["id"] for run in runs for a in run if a.get("rule")]
    lines.append(f"- Rule overrides of the LLM judge: {len(overridden)}" + (f" ({', '.join(overridden)})" if overridden else ""))
    lines.append(f"- Cost: ${cost:.3f} total (generation + judge + pipeline LLM calls). "
                 f"Generation latency p50 {lat[len(lat) // 2]:.1f}s, max {lat[-1]:.1f}s")

    by_type = defaultdict(list)
    for run in runs:
        for a in run:
            by_type[a["type"]].append(GRADE_POINTS[a["verdict"]["correctness"]])
    lines += ["", "### Answer score by question type", "", "| type | answers | score |", "|---|---|---|"]
    lines += [f"| {t} | {len(v)} | {fmt(mean(v))} |" for t, v in sorted(by_type.items())]

    # Where does each failure come from? Retrieval (evidence not in the top-k) or generation?
    hit = {r["id"]: r["metrics"][f"evidence_hit@{top_k}"] for r in retrieval_rows if r["metrics"]["has_evidence"]}
    grid = Counter()
    for run in runs:
        for a in run:
            if a["id"] in hit:
                grid[(hit[a["id"]], a["verdict"]["correctness"] == "correct")] += 1
    lines += ["", f"### Retrieval vs generation (answers to questions with evidence, all runs)", "",
              f"| | answer correct | answer not correct |", "|---|---|---|",
              f"| evidence in top-{top_k} | {grid[(True, True)]} | {grid[(True, False)]} (generation problem) |",
              f"| evidence not in top-{top_k} | {grid[(False, True)]} (correct anyway: check faithfulness) "
              f"| {grid[(False, False)]} (retrieval problem) |"]

    lines += ["", "### Per question (correctness in each run)", "", "| id | type | " +
              " | ".join(f"run {i + 1}" for i in range(len(runs))) + " |", "|---|---|" + "---|" * len(runs)]
    for i, a in enumerate(runs[0]):
        lines.append(f"| {a['id']} | {a['type']} | " + " | ".join(run[i]["verdict"]["correctness"] for run in runs) + " |")
    return "\n".join(lines)


# ------------------------------------------------------------------ main

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="phase1_baseline")
    ap.add_argument("--index-dir", type=Path, help="override the phase's index (e.g. a smoke index)")
    ap.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    ap.add_argument("--mode", choices=["retrieval", "full"], default="retrieval")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--judge-model", default=JUDGE_MODEL)
    ap.add_argument("--fake-llm", action="store_true", help="offline fake LLM: tests plumbing, costs nothing")
    ap.add_argument("--limit", type=int, help="only the first N questions")
    ap.add_argument("--run-name", help="default: timestamp + mode")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="override a config field of the phase (repeatable)")
    ap.add_argument("--langfuse-dataset", metavar="NAME",
                    help="run as a Langfuse experiment over this dataset's items (localhost only; 1 run)")
    args = ap.parse_args()

    questions = [json.loads(l) for l in open(args.questions)][: args.limit]
    kwargs = {"fake_llm": args.fake_llm}
    if args.set:
        bad = [s for s in args.set if "=" not in s]
        if bad:
            raise SystemExit(f"--set expects KEY=VALUE, got {bad}")
        kwargs["overrides"] = dict(s.split("=", 1) for s in args.set)
    if args.index_dir:
        kwargs["index_dir"] = args.index_dir
    pipeline = load_pipeline(args.phase, **kwargs)
    desc = pipeline.describe()
    top_k = desc["config"].get("top_k", 5)

    run_name = args.run_name or datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{args.mode}" + ("-fake" if args.fake_llm else "")
    out = RESULTS_ROOT / args.phase / run_name
    out.mkdir(parents=True, exist_ok=True)
    (out / "config.json").write_text(json.dumps({
        "args": {k: str(v) for k, v in vars(args).items()}, "pipeline": desc,
        "corpus_fingerprint": corpus_fingerprint(),
        "questions_sha256": hashlib.sha256(args.questions.read_bytes()).hexdigest()[:12],
        "git": git_commit(), "judge_model": args.judge_model,
    }, indent=2, default=str))

    docs = load_documents({s for q in questions for s in q["sources"]})
    golds = {q["id"]: build_gold(q, docs) for q in questions}
    lf_answers, lf_timing = None, None
    t_loop = time.perf_counter()
    if args.langfuse_dataset:
        from rag_lab.eval.langfuse_datasets import refuse_holdout

        refuse_holdout(args.questions)
        if args.runs != 1:
            raise SystemExit("--langfuse-dataset runs one pass (--runs 1)")
        judge_llm = make_llm(fake=args.fake_llm) if args.mode == "full" else None
        retrieval_rows, lf_answers, lf_timing = eval_langfuse(pipeline, questions, golds, args, judge_llm)
    else:
        retrieval_rows = eval_retrieval(pipeline, questions, golds)
    loop_s = time.perf_counter() - t_loop
    with open(out / "retrieval.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in retrieval_rows)
    timing = {"loop_s": round(loop_s, 2), "sum_latency_s": round(sum(r["latency_s"] for r in retrieval_rows), 2),
              **(lf_timing or {})}
    (out / "timing.json").write_text(json.dumps(timing, indent=2))
    summary = [f"# {args.phase} — {run_name}", "",
               f"Index: `{desc['index_dir']}` ({desc['index_manifest']['n_chunks']:,} chunks, corpus "
               f"`{desc['index_manifest']['corpus_fingerprint']}`) · questions: `{args.questions.name}` "
               f"({len(questions)}) · git `{git_commit()}`", "",
               retrieval_summary(retrieval_rows, top_k)]

    if args.mode == "full" and lf_answers is not None:
        with open(out / "answers_run1.jsonl", "w") as f:
            f.writelines(json.dumps(a, ensure_ascii=False) + "\n" for a in lf_answers)
        summary += ["", generation_summary([lf_answers], retrieval_rows, top_k)]
    elif args.mode == "full":
        judge_llm = make_llm(fake=args.fake_llm)
        runs = []
        for i in range(args.runs):
            with ThreadPoolExecutor(args.workers) as pool:
                run = list(pool.map(lambda q: answer_and_judge(pipeline, judge_llm, q, args.judge_model), questions))
            runs.append(run)
            with open(out / f"answers_run{i + 1}.jsonl", "w") as f:
                f.writelines(json.dumps(a, ensure_ascii=False) + "\n" for a in run)
            print(f"run {i + 1}/{args.runs} done")
        summary += ["", generation_summary(runs, retrieval_rows, top_k)]

    text = "\n".join(summary) + "\n"
    (out / "summary.md").write_text(text)
    print(text)
    print(f"results: {out}")


if __name__ == "__main__":
    main()
