"""G0, prompt half: the agent's single turn sends Phase 6's generator exactly the same messages.

Both pipelines answer the 92 dev questions with the offline FakeLLM (free) on the same Qdrant, with
the same embedder and reranker objects; the agent's own checkpointer is in-memory and unused.
Counts per question: same top 5, byte-identical messages, LLM calls before retrieval.
Then latency, paired: each question's retrieval (k=20) timed through both, in alternating order,
three rounds, after a warm-up; the median per-question difference is the agent's overhead.

  uv run python -m rag_lab.experiments.phases.phase8_agent.g0_prompts
"""

import json
import statistics as st
import time

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.memory import make_checkpointer
from rag_lab.core.config import RAGConfig
from rag_lab.core.paths import EVAL_DIR, RESULTS_ROOT
from rag_lab.eval.registry import load_pipeline


def main() -> None:
    questions = [json.loads(line) for line in open(EVAL_DIR / "questions_v2.jsonl")]
    p6 = load_pipeline("phase6_qdrant", fake_llm=True)
    agent = RAGAgent(RAGConfig(), fake_llm=True, embedder=p6.embedder,
                     reranker=p6.reranker, checkpointer=make_checkpointer("memory"))
    rows = []
    for q in questions:
        a, b = agent.answer(q["question"]), p6.answer(q["question"])
        calls = [c["node"] for c in a.info["llm_calls"]]
        rows.append({"id": q["id"], "same_top5": [r.chunk.chunk_id for r in a.retrieved] == [r.chunk.chunk_id for r in b.retrieved],
                     "same_messages": a.messages == b.messages, "llm_calls": calls,
                     "calls_before_retrieval": 0 if calls == ["generate"] else len(calls)})
    diffs = []
    agent.retrieve(questions[0]["question"], 20), p6.retrieve(questions[0]["question"], 20)  # warm-up
    for rnd in range(3):
        for n, q in enumerate(questions):
            order = (agent, p6) if (n + rnd) % 2 == 0 else (p6, agent)
            t = {}
            for p in order:
                t0 = time.perf_counter()
                p.retrieve(q["question"], 20)
                t[p is agent] = time.perf_counter() - t0
            diffs.append(t[True] - t[False])
    out = RESULTS_ROOT / "production" / "G0-prompts"
    out.mkdir(parents=True, exist_ok=True)
    summary = {"n": len(rows), "same_top5": sum(r["same_top5"] for r in rows),
               "same_messages": sum(r["same_messages"] for r in rows),
               "llm_calls_before_retrieval": sum(r["calls_before_retrieval"] for r in rows),
               "differing": [r["id"] for r in rows if not (r["same_top5"] and r["same_messages"])],
               "paired_latency_ms": {"n_pairs": len(diffs), "median_agent_minus_p6": round(1000 * st.median(diffs), 2),
                                     "p25": round(1000 * st.quantiles(diffs, n=4)[0], 2),
                                     "p75": round(1000 * st.quantiles(diffs, n=4)[2], 2),
                                     "agent_slower_share": round(sum(d > 0 for d in diffs) / len(diffs), 3)}}
    (out / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
