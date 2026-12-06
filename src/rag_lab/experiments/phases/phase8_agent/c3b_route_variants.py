"""C3b: post-hoc analysis of C3 — ways to keep Jev routing that can't (or rarely) hurt. Free, offline.

Replays dev v2 with Jev's *saved* answers from results/production/C3-route-jev/jev_cache.jsonl (a
cache miss raises: no API call is possible) and the local index, Qdrant and reranker. Variants:

  C1         no routing (served)
  hard       filter by the routed source (+ edition) as in C3
  edition    filter only when a confident edition was routed (source + edition), else unfiltered
  structured filter only when the routed source is rulebook or larc, else unfiltered
  union      rerank C1's pool + the filtered pool together; the reranker picks the top k
  guard      run both; keep the filtered list only if its top-1 rerank score >= C1's top-1

Everything here was chosen after seeing C3's results on these 92 questions, so any variant that
looks good is a candidate for a new, pre-registered test, not an adoption.

  uv run python -m rag_lab.experiments.phases.phase8_agent.c3b_route_variants
"""

import json
import statistics as st

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.nodes import AgentNodes
from rag_lab.agent.routing import JevRouter
from rag_lab.core.config import RAGConfig
from rag_lab.core.corpus import load_documents
from rag_lab.core.paths import DEFAULT_QUESTIONS, RESULTS_ROOT
from rag_lab.core.types import RetrievedChunk
from rag_lab.eval.metrics import build_gold, score_question
from rag_lab.eval.stats import fmt_p, sign_test

RUN = RESULTS_ROOT / "production" / "C3-route-jev"
OUT = RESULTS_ROOT / "production" / "C3b-route-variants"
VARIANTS = ("C1", "hard", "edition", "structured", "union", "guard")


class NoCallClient:
    provider, model = "typesafe", "jev-1.14.0"

    def decide(self, state, questions):
        raise RuntimeError("cache miss: C3b never calls Jev")


def main() -> None:
    questions = [json.loads(line) for line in open(DEFAULT_QUESTIONS)]
    docs = load_documents({s for q in questions for s in q["sources"]})
    golds = {q["id"]: build_gold(q, docs) for q in questions}
    router = JevRouter(0.9, client=NoCallClient(), cache_path=RUN / "jev_cache.jsonl")
    router.cache_path = None  # read only
    agent = RAGAgent(RAGConfig())
    ret, cfg = agent.retriever, agent.cfg
    ret.search(questions[0]["question"], 5)  # warm-up

    rows = []
    for q in questions:
        text, gold_types = q["question"], {s.split(":", 1)[0] for s in q["sources"]}
        route = router.route(text)
        if route.get("error"):
            raise SystemExit(f"{q['id']}: {route['error']}")
        flt = AgentNodes.search_filter(route)
        qvec = ret.embedder.embed_query(text, prefix=cfg.query_prefix)
        n = ret.depth(20)
        pool_c1 = ret.first_stage(qvec, text, n)
        pool_f = ret.first_stage(qvec, text, n, flt) if flt else pool_c1
        scored = {r.chunk.chunk_id: r for r in ret.rank(text, list(dict.fromkeys(pool_c1 + pool_f)), 10**6)}
        def top(pool):  # one list, ranks renumbered (score_question reads .rank)
            best = sorted((scored[ret.chunks[i].chunk_id] for i in pool), key=lambda r: -r.score)[:20]
            return [RetrievedChunk(rank=n + 1, score=r.score, chunk=r.chunk) for n, r in enumerate(best)]
        c1, hard = top(pool_c1), top(pool_f)
        f = route["filters"]
        lists = {"C1": c1, "hard": hard,
                 "edition": hard if f.get("edition") else c1,
                 "structured": hard if f.get("source") in ("rulebook", "larc") else c1,
                 "union": top(list(dict.fromkeys(pool_c1 + pool_f))),
                 "guard": hard if hard and hard[0].score >= c1[0].score else c1}
        row = {"id": q["id"], "type": q["type"], "gold_types": sorted(gold_types), "filters": f,
               "top1_score": {"C1": round(c1[0].score, 3), "hard": round(hard[0].score, 3)}}
        for v, lst in lists.items():
            m = score_question(lst, golds[q["id"]])
            row[v] = {"has_evidence": m["has_evidence"], "hit5": bool(m["evidence_hit@5"]), "rr10": m["rr@10"],
                      "rank": m["first_evidence_rank"], "off5": sum(r.chunk.source not in gold_types for r in lst[:5]),
                      "top5": [r.chunk.chunk_id for r in lst[:5]]}
        rows.append(row)

    ev = [r for r in rows if r["C1"]["has_evidence"]]
    rk = lambda r, v: r[v]["rank"] or 99
    lines = ["# C3b: routing variants on dev v2, replayed from C3's saved Jev answers (free, post-hoc)", "",
             "| variant | hit@5 | MRR | off-source / q (top 5) | better / worse vs C1 | hit@5 lost | hit@5 gained |",
             "|---|---|---|---|---|---|---|"]
    summary = {}
    for v in VARIANTS:
        b = sum(rk(r, v) < rk(r, "C1") for r in ev)
        w = sum(rk(r, v) > rk(r, "C1") for r in ev)
        lost = [r["id"] for r in ev if r["C1"]["hit5"] and not r[v]["hit5"]]
        gained = [r["id"] for r in ev if r[v]["hit5"] and not r["C1"]["hit5"]]
        s = {"hit5": st.mean(r[v]["hit5"] for r in ev), "mrr": st.mean(r[v]["rr10"] for r in ev),
             "off5": st.mean(r[v]["off5"] for r in rows), "better": b, "worse": w, "lost": lost, "gained": gained}
        summary[v] = s
        lines.append(f"| {v} | {s['hit5']:.2%} | {s['mrr']:.4f} | {s['off5']:.2f} | {b} / {w} "
                     f"({fmt_p(sign_test(b, w)) if b + w else '–'}) | {', '.join(lost) or '–'} | {', '.join(gained) or '–'} |")
    wrong = [r for r in rows if r["filters"].get("source") and (r["filters"]["source"] not in r["gold_types"]
                                                                or len(r["gold_types"]) > 1)]
    right = [r for r in rows if r["filters"].get("source") and r not in wrong]
    lines += ["", "Top-1 rerank score, filtered minus unfiltered (a filter can only lower or keep it):",
              f"- right routes ({len(right)}): median {st.median(r['top1_score']['hard'] - r['top1_score']['C1'] for r in right):+.2f}",
              f"- wrong routes ({len(wrong)}): median {st.median(r['top1_score']['hard'] - r['top1_score']['C1'] for r in wrong):+.2f}"]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
