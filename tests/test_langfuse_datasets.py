"""Langfuse datasets/experiments: guards, idempotent upload, score mapping. No network (fake client)."""

import json
from types import SimpleNamespace

import pytest

from rag_lab.core.paths import DEFAULT_QUESTIONS, EVAL_DIR
from rag_lab.eval import langfuse_datasets as lfd


class FakeLangfuse:
    def __init__(self):
        self.datasets, self.items = {}, {}

    def create_dataset(self, name, description=None, metadata=None):
        self.datasets[name] = metadata

    def create_dataset_item(self, dataset_name, id, input, expected_output, metadata):
        self.items[id] = SimpleNamespace(id=id, input=input, expected_output=expected_output, metadata=metadata,
                                         dataset=dataset_name)

    def get_dataset(self, name):
        return SimpleNamespace(items=[i for i in self.items.values() if i.dataset == name])

    def flush(self):
        pass

    def run_experiment(self, *, name, run_name, description, data, task, evaluators, run_evaluators, max_concurrency,
                       metadata):
        assert max_concurrency == 1
        results = []
        for item in data:
            out = task(item=item)
            evals = [e for f in evaluators for e in f(input=item.input, output=out, expected_output=item.expected_output,
                                                       metadata=item.metadata)]
            results.append(SimpleNamespace(item=item, output=out, evaluations=evals, trace_id="t", experiment_id="x"))
        return SimpleNamespace(item_results=results, run_evaluations=[e for f in run_evaluators for e in f(item_results=results)])


def test_holdout_paths_are_refused_without_reading_them():
    for p in (EVAL_DIR / "holdout" / "questions_test.jsonl", EVAL_DIR / "holdout", "eval/holdout/anything.jsonl"):
        with pytest.raises(lfd.GuardError):
            lfd.refuse_holdout(p)
    with pytest.raises(lfd.GuardError):
        lfd.upload(EVAL_DIR / "holdout" / "questions_test.jsonl", client=FakeLangfuse())
    assert lfd.refuse_holdout(DEFAULT_QUESTIONS) == DEFAULT_QUESTIONS.resolve()


@pytest.mark.parametrize("url", ["https://cloud.langfuse.com", "http://10.0.0.5:3000", "", "http://localhost.evil.com"])
def test_non_localhost_server_is_refused(monkeypatch, url):
    monkeypatch.setattr(lfd, "ENV_FILE", EVAL_DIR / "no-such.env")
    monkeypatch.setenv("LANGFUSE_BASE_URL", url)
    monkeypatch.delenv("LANGFUSE_HOST", raising=False)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    with pytest.raises(lfd.GuardError, match="not localhost"):
        lfd.langfuse_client()


def test_upload_twice_keeps_one_item_per_question():
    lf = FakeLangfuse()
    n = sum(1 for _ in open(DEFAULT_QUESTIONS))
    assert lfd.upload(client=lf)["items_on_server"] == n
    assert lfd.upload(client=lf)["items_on_server"] == n
    item = lf.items[lfd.item_id(lfd.DATASET, "q01")]
    assert item.input == {"question": json.loads(open(DEFAULT_QUESTIONS).readline())["question"]}
    assert item.metadata["id"] == "q01" and all(isinstance(e, str) for e in item.expected_output["evidence"])


def row(qid, has_ev=True, hit=True, rr=0.5, lat=0.25):
    return {"id": qid, "metrics": {"has_evidence": has_ev, "evidence_hit@5": hit, "rr@10": rr, "first_evidence_rank": 2},
            "latency_s": lat, "stages": {"extra_cost_usd": 0.0}, "top": [{"chunk_id": f"c{i}"} for i in range(20)]}


def test_scores_match_results_rules():
    names = lambda out: sorted(e.name for e in lfd.item_scores(out))
    assert names(lfd.output_of(row("a"))) == ["cost_usd", "hit_at_5", "latency_ms", "mrr"]
    assert names(lfd.output_of(row("b", has_ev=False))) == ["cost_usd", "latency_ms"]  # as in results/: no evidence, no hit/MRR
    full = lfd.output_of(row("c"), {"answer": "x", "verdict": {"correctness": "partial", "faithfulness": "faithful"},
                                    "gen": {"cost": 0.002}})
    assert names(full) == ["cost_usd", "faithfulness", "grounded", "hit_at_5", "latency_ms", "mrr"]
    assert full["grounded"] == 0.5 and full["cost_usd"] == 0.002


def test_experiment_runs_each_item_once_and_aggregates():
    lf = FakeLangfuse()
    lfd.upload(client=lf)
    rows = {}

    def task_row(qid, question):
        rows[qid] = row(qid, has_ev=qid != "q30", hit=qid.startswith("q"))
        return lfd.output_of(rows[qid])

    result, _ = lfd.run_experiment("test", "r1", task_row, client=lf)
    assert len(rows) == len(result.item_results) == sum(1 for _ in open(DEFAULT_QUESTIONS))
    means = {e.name: e.value for e in result.run_evaluations}
    ev = [r for r in rows.values() if r["metrics"]["has_evidence"]]
    assert means["mean_hit_at_5"] == pytest.approx(sum(r["metrics"]["evidence_hit@5"] for r in ev) / len(ev))
