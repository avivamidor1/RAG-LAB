"""Langfuse Datasets and Experiments for the eval harness (self-hosted, localhost only).

  uv run python -m rag_lab.eval.langfuse_datasets upload                 # dev v2 -> dataset rag-lab-dev-v2
  uv run python -m rag_lab.eval.langfuse_datasets backfill               # canonical past runs, as imported experiments
  uv run python -m rag_lab.eval.run_eval --phase production --langfuse-dataset rag-lab-dev-v2 --run-name L2

Upload: one dataset item per question; the item id is derived from the question id, so a second
upload updates the items instead of adding copies. input = the question; expected output = the gold
answer and evidence snippets; metadata = id, type, set, sources, answerability.

Experiments: run_eval's per-question work runs as the task of `Langfuse.run_experiment` (one trace
per item, linked to its dataset item; the agent's nodes nest under it when tracing is on), and the
evaluators turn the same per-question metrics into scores:
  hit_at_5, mrr        questions with locatable evidence (as in results/)
  latency_ms, cost_usd every question
  grounded, faithfulness  full mode
`results/` stays the source of truth: run_eval writes the same files either way.

Guards (both raise before any network call):
  - a path under eval/holdout/ is refused: the test set never leaves results/ or enters Langfuse;
  - a LANGFUSE_BASE_URL that isn't localhost is refused: nothing leaves this machine.
"""

import argparse
import json
import os
import statistics as st
import time
from pathlib import Path
from urllib.parse import urlparse

from rag_lab.core.paths import DEFAULT_QUESTIONS, ENV_FILE, EVAL_DIR, RESULTS_ROOT

DATASET = "rag-lab-dev-v2"
HOLDOUT_DIR = EVAL_DIR / "holdout"
CANONICAL_RUNS = {  # dev v2 runs shown side by side in the Experiments UI
    "P1 dense baseline": "phase1_baseline/v2-P1-latency",
    "P2 hybrid RRF": "phase2_hybrid/v2-P2-latency",
    "P3 structure-aware chunks": "phase3_chunking/v2-P3-latency",
    "P4 R1 MiniLM rerank": "phase4_rerank/A1-minilm",
    "P6 C1 Qdrant": "phase6_qdrant/P6-default",
    "P8 production agent": "production/G0",
}


class GuardError(SystemExit):
    pass


def refuse_holdout(path: Path | str) -> Path:
    p = Path(path).resolve()
    if p == HOLDOUT_DIR.resolve() or HOLDOUT_DIR.resolve() in p.parents or "holdout" in p.parts:
        raise GuardError(f"refused: {p} is the held-out test set; it never goes to Langfuse")
    return p


def langfuse_client(timeout: int = 10):
    """A Langfuse client for a localhost server, or an error. Keys come from .env; never printed."""
    if ENV_FILE.exists():
        from dotenv import load_dotenv

        load_dotenv(ENV_FILE, override=False)
    url = os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST") or ""
    if urlparse(url).hostname not in ("localhost", "127.0.0.1", "::1"):
        raise GuardError("refused: LANGFUSE_BASE_URL is not localhost (data stays on this machine)")
    if not (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY")):
        raise GuardError("LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY are not set in .env")
    from langfuse import Langfuse

    client = Langfuse(timeout=timeout)
    if not client.auth_check():
        raise GuardError("Langfuse auth check failed")
    return client


def item_id(dataset: str, qid: str) -> str:
    return f"{dataset}__{qid}"


def dataset_item(q: dict) -> dict:
    return {"input": {"question": q["question"]},
            "expected_output": {"answer": q.get("answer"), "evidence": [e if isinstance(e, str) else e.get("text")
                                                                      for e in q.get("evidence") or []]},
            "metadata": {"id": q["id"], "type": q["type"], "set": q.get("set"), "sources": q.get("sources"),
                         "answerability": q.get("answerability")}}


def upload(questions_path: Path | str = DEFAULT_QUESTIONS, dataset: str = DATASET, client=None) -> dict:
    path = refuse_holdout(questions_path)
    questions = [json.loads(line) for line in open(path)]
    lf = client or langfuse_client()
    lf.create_dataset(name=dataset, description=f"rag-lab dev questions ({path.name}); never the held-out set",
                      metadata={"source_file": path.name, "n": len(questions)})
    for q in questions:
        lf.create_dataset_item(dataset_name=dataset, id=item_id(dataset, q["id"]), **dataset_item(q))
    lf.flush()
    n = len(lf.get_dataset(dataset).items)
    return {"dataset": dataset, "uploaded": len(questions), "items_on_server": n}


# ------------------------------------------------------------------ experiments

def item_scores(output: dict) -> list:
    """Scores for one item from the task's output (the same numbers results/ stores)."""
    from langfuse import Evaluation

    ev = [Evaluation(name="latency_ms", value=round(1000 * output["latency_s"], 3)),
          Evaluation(name="cost_usd", value=output["cost_usd"])]
    if output["has_evidence"]:
        ev += [Evaluation(name="hit_at_5", value=float(output["hit_at_5"])), Evaluation(name="mrr", value=output["mrr"])]
    if output.get("grounded") is not None:
        ev += [Evaluation(name="grounded", value=output["grounded"]),
               Evaluation(name="faithfulness", value=output["faithfulness"])]
    return ev


def evaluator(*, input, output, expected_output, metadata, **kwargs):
    return item_scores(output)


def run_means(*, item_results, **kwargs):
    from langfuse import Evaluation

    outs = [r.output for r in item_results if r.output]
    ev = [o for o in outs if o["has_evidence"]]
    res = [Evaluation(name="mean_hit_at_5", value=st.mean(float(o["hit_at_5"]) for o in ev)),
           Evaluation(name="mean_mrr", value=st.mean(o["mrr"] for o in ev)),
           Evaluation(name="p50_latency_ms", value=1000 * st.median(o["latency_s"] for o in outs)),
           Evaluation(name="total_cost_usd", value=sum(o["cost_usd"] for o in outs))]
    if outs and outs[0].get("grounded") is not None:
        res.append(Evaluation(name="mean_grounded", value=st.mean(o["grounded"] for o in outs)))
    return res


def output_of(row: dict, answer: dict | None = None) -> dict:
    """The small, JSON-safe output a trace stores, from run_eval's retrieval row (+ answer row)."""
    from rag_lab.eval.stats import grounded_points

    m = row["metrics"]
    out = {"id": row["id"], "top5": [t["chunk_id"] for t in row["top"][:5]], "has_evidence": m["has_evidence"],
           "hit_at_5": bool(m["evidence_hit@5"]) if m["has_evidence"] else None,
           "mrr": m["rr@10"] if m["has_evidence"] else None, "first_evidence_rank": m["first_evidence_rank"],
           "latency_s": row.get("latency_s", 0.0), "cost_usd": float((row.get("stages") or {}).get("extra_cost_usd", 0.0))}
    if answer:
        out |= {"answer": answer["answer"], "grounded": grounded_points(answer["verdict"]),
                "faithfulness": 1.0 if answer["verdict"]["faithfulness"] == "faithful" else 0.0,
                "cost_usd": out["cost_usd"] + answer["gen"]["cost"]}
    return out


def run_experiment(name: str, run_name: str, task_row, dataset: str = DATASET, description: str = "",
                   metadata: dict | None = None, client=None):
    """Run `task_row(qid, question) -> output dict` over the dataset's items, sequentially.
    Returns (ExperimentResult, seconds)."""
    lf = client or langfuse_client()
    items = lf.get_dataset(dataset).items

    def task(*, item, **kwargs):
        return task_row(item.metadata["id"], item.input["question"])

    t0 = time.perf_counter()
    result = lf.run_experiment(name=name, run_name=run_name, description=description, data=items, task=task,
                               evaluators=[evaluator], run_evaluators=[run_means], max_concurrency=1,
                               metadata={k: str(v) for k, v in (metadata or {}).items()})
    lf.flush()
    return result, time.perf_counter() - t0


def experiment_trace_ids(experiment_id: str, client=None, hours: int = 48) -> list[str]:
    """Trace ids of an experiment's items, read from the server."""
    import datetime as dt

    lf = client or langfuse_client()
    since, ids, cursor = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours), [], None
    while True:
        page = lf.api.experiments.list_items(from_start_time=since, experiment_id=experiment_id, limit=100, cursor=cursor)
        ids += [i.trace_id for i in page.data]
        cursor = getattr(page.meta, "cursor", None)
        if not cursor or not page.data:
            return list(dict.fromkeys(ids))


def server_means(trace_ids: list[str], names=("hit_at_5", "mrr", "latency_ms", "cost_usd"), client=None,
                 wait_s: float = 60.0) -> dict:
    """Read each trace's scores back from the server and average them per name. Scores are ingested
    asynchronously, so this waits (up to wait_s) until every trace has its latency score."""
    lf = client or langfuse_client()
    deadline = time.monotonic() + wait_s
    while True:
        by_trace = {t: lf.api.scores.get_many(trace_id=t, limit=50).data for t in trace_ids}
        if all(any(x.name == "latency_ms" for x in v) for v in by_trace.values()) or time.monotonic() > deadline:
            break
        time.sleep(3)
    out = {"traces": len(trace_ids), "traces_with_scores": sum(bool(v) for v in by_trace.values()),
           "scores_per_trace": sorted({len(v) for v in by_trace.values()})}
    for name in names:
        vals = [x.value for v in by_trace.values() for x in v if x.name == name]
        out[name] = {"n": len(vals), "mean": round(st.mean(vals), 6) if vals else None}
    return out


def backfill(dataset: str = DATASET, runs: dict[str, str] = CANONICAL_RUNS, client=None) -> list[dict]:
    """Import stored dev runs as experiments: the task returns the stored output (free, no pipeline)."""
    from rag_lab.eval.compare import load_answers

    lf = client or langfuse_client()
    report = []
    for label, run in runs.items():
        run_dir = refuse_holdout(RESULTS_ROOT / run)
        rows = {r["id"]: r for r in map(json.loads, open(run_dir / "retrieval.jsonl"))}
        answers = {}
        f = run_dir / "answers_run1.jsonl"
        if f.exists() and load_answers(run_dir):
            verdicts = {i: dict(v) for i, v in load_answers(run_dir)[0].items()}
            hand = run_dir / "hand_grades.jsonl"  # approved corrections win, as in benchmark_table
            for g in (map(json.loads, open(hand)) if hand.exists() else []):
                verdicts[g["id"]]["correctness"] = g["correctness"]
            answers = {a["id"]: {**a, "verdict": verdicts[a["id"]]} for a in map(json.loads, open(f))}
        suffix = " (hand grades applied)" if (run_dir / "hand_grades.jsonl").exists() else ""
        result, secs = run_experiment(label, f"imported: {run}{suffix}", lambda qid, q: output_of(rows[qid], answers.get(qid)),
                                      dataset, description=f"imported from results/{run} (stored outputs, no live spans)",
                                      metadata={"imported": True, "source": f"results/{run}"}, client=lf)
        report.append({"label": label, "run": run, "items": len(result.item_results), "seconds": round(secs, 1)})
        print(report[-1])
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["upload", "backfill"])
    ap.add_argument("--questions", default=str(DEFAULT_QUESTIONS))
    ap.add_argument("--dataset", default=DATASET)
    ap.add_argument("--only", nargs="*", help="backfill: only these labels")
    args = ap.parse_args()
    if args.command == "upload":
        print(json.dumps(upload(args.questions, args.dataset), indent=2))
    else:
        backfill(args.dataset, {k: v for k, v in CANONICAL_RUNS.items() if not args.only or k in args.only})


if __name__ == "__main__":
    main()
