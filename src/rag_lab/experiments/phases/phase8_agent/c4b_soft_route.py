"""C4b: soft routing (Option A) replayed on dev v2 from C4's saved Jev v2 answers. Free, offline.

Same Jev answers and policy v2 decisions as C4 Step 1, read from
results/production/C4-step1-dev/jev_cache.jsonl (a cache miss raises: no API call is possible).
What changes is what a confident SOURCE label does, when no edition was routed:

  C1               no routing (served)
  C1_dedupe        no routing, dedupe when P(none) >= 0.9
  v13              C4's policy: hard source filter (+ edition) + dedupe
  edition_dedupe   control: edition -> hard filter, no source filter or boost; + dedupe
  rrf_x{m}         Option A as specified: edition -> hard filter; source -> multiply the RRF score
                   of chunks from that source by m before the top-50 cut (the pool for the reranker),
                   then rerank WITHOUT a boost; + dedupe
  rerank_x{m}      extra, beyond the request: the same, but the boost is applied after the reranker,
                   to sigmoid(cross-encoder logit), so it can reorder the top 5 directly

The RRF boost re-fuses dense top 50 + sparse top 50 (the served depths) from the same Qdrant
query, asking for all fused candidates (up to 100) instead of the top 50. Unboosted, its top 50
is C1's pool (up to the RRF tie nondeterminism documented in C4).

Chosen after seeing C4 on these 92 questions: a candidate for the blind set, not evidence.

  uv run python -m rag_lab.experiments.phases.phase8_agent.c4b_soft_route
"""

import json
import math
import statistics as st

import numpy as np
from qdrant_client import models

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.nodes import AgentNodes
from rag_lab.agent.routing import JevRouter
from rag_lab.core.config import RAGConfig
from rag_lab.core.corpus import load_documents
from rag_lab.core.paths import DEFAULT_QUESTIONS, RESULTS_ROOT
from rag_lab.core.types import RetrievedChunk
from rag_lab.eval.metrics import build_gold, score_question
from rag_lab.eval.stats import fmt_p, sign_test
from rag_lab.ingestion.qdrant_indexer import DENSE, SPARSE
from rag_lab.retrieval.dedupe import dedupe_rulebook

C4 = RESULTS_ROOT / "production" / "C4-step1-dev"
OUT = RESULTS_ROOT / "production" / "C4b-soft-route"
MULTS = (1.10, 1.15, 1.25)
VARIANTS = ("C1", "C1_dedupe", "v13", "edition_dedupe", *(f"rrf_x{m:.2f}" for m in MULTS), *(f"rerank_x{m:.2f}" for m in MULTS))
WATCH = ("q23", "n04", "n16", "n14", "q13", "n09")


class NoCallClient:
    provider, model = "typesafe", "jev-1.14.0"

    def decide(self, state, questions):
        raise RuntimeError("cache miss: C4b never calls Jev")


def fused(ret, qvec, text) -> list[tuple[int, float]]:
    """Served hybrid (dense 50 + sparse 50, server RRF), unfiltered, every fused candidate with its score."""
    b, c = ret.backend, ret.cfg
    prefetch = [models.Prefetch(query=np.asarray(qvec, dtype=np.float32).tolist(), using=DENSE,
                                limit=c.candidates, params=b.params)]
    q = b.sparse_query(text)
    if q is not None:
        prefetch.append(models.Prefetch(query=q, using=SPARSE, limit=c.candidates))
    res = b.client.query_points(b.collection, prefetch=prefetch, query=models.RrfQuery(rrf=models.Rrf(k=c.rrf_k + 1)),
                                limit=2 * c.candidates, with_payload=False)
    return [(int(p.id), float(p.score)) for p in res.points]


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def main() -> None:
    questions = [json.loads(line) for line in open(DEFAULT_QUESTIONS)]
    docs = load_documents({s for q in questions for s in q["sources"]})
    golds = {q["id"]: build_gold(q, docs) for q in questions}
    router = JevRouter(0.9, client=NoCallClient(), cache_path=C4 / "jev_cache.jsonl", prompt="v2")
    router.cache_path = None  # read only
    agent = RAGAgent(RAGConfig())
    ret, cfg = agent.retriever, agent.cfg
    ret.search(questions[0]["question"], 5)  # warm-up

    rows, pool_match, boost_changed = [], 0, {m: 0 for m in MULTS}
    for q in questions:
        text, gold_types = q["question"], {s.split(":", 1)[0] for s in q["sources"]}
        route = router.route(text)
        if route.get("error"):
            raise SystemExit(f"{q['id']}: {route['error']}")
        f, d = route["filters"], bool(route.get("dedupe"))
        qvec = ret.embedder.embed_query(text, prefix=cfg.query_prefix)
        n = ret.depth(20)
        pool_c1 = ret.first_stage(qvec, text, n)
        hard = ret.first_stage(qvec, text, n, AgentNodes.search_filter(route)) if f else pool_c1
        cands = fused(ret, qvec, text)
        pool_match += {i for i, _ in cands[:n]} == set(pool_c1)
        soft_src = f.get("source") if f and "edition" not in f else None

        def boosted_pool(m):
            if f.get("edition"):
                return hard  # an explicit edition keeps its hard filter
            if not soft_src:
                return pool_c1
            s = sorted(cands, key=lambda t: -t[1] * (m if ret.chunks[t[0]].source == soft_src else 1.0))
            return [i for i, _ in s[:n]]

        for m in MULTS:
            boost_changed[m] += bool(soft_src) and set(boosted_pool(m)) != {i for i, _ in cands[:n]}
        pools = {"C1": pool_c1, "v13": hard, **{f"rrf_x{m:.2f}": boosted_pool(m) for m in MULTS}}
        every = list(dict.fromkeys(i for p in pools.values() for i in p))
        scored = {r.chunk.chunk_id: r for r in ret.rank(text, every, 10**6)}

        def ranked(pool, dedupe, m=1.0):
            def key(r):
                p = sigmoid(r.score)
                return -(p * m if soft_src and r.chunk.source == soft_src else p)
            best = sorted((scored[ret.chunks[i].chunk_id] for i in pool), key=key)
            best = [RetrievedChunk(rank=i + 1, score=r.score, chunk=r.chunk) for i, r in enumerate(best)]
            return (dedupe_rulebook(best)[0] if dedupe else best)[:20]

        lists = {"C1": ranked(pool_c1, False), "C1_dedupe": ranked(pool_c1, d), "v13": ranked(hard, d),
                 "edition_dedupe": ranked(hard if f.get("edition") else pool_c1, d)}
        for m in MULTS:
            lists[f"rrf_x{m:.2f}"] = ranked(pools[f"rrf_x{m:.2f}"], d)
            lists[f"rerank_x{m:.2f}"] = ranked(hard if f.get("edition") else pool_c1, d, m)
        row = {"id": q["id"], "type": q["type"], "gold_types": sorted(gold_types), "filters": f, "dedupe": d,
               "soft_source": soft_src}
        for v, lst in lists.items():
            mm = score_question(lst, golds[q["id"]])
            row[v] = {"has_evidence": mm["has_evidence"], "hit5": bool(mm["evidence_hit@5"]), "rr10": mm["rr@10"],
                      "rank": mm["first_evidence_rank"], "off5": sum(r.chunk.source not in gold_types for r in lst[:5]),
                      "top5": [r.chunk.chunk_id for r in lst[:5]]}
        rows.append(row)

    ev = [r for r in rows if r["C1"]["has_evidence"]]
    rk = lambda r, v: r[v]["rank"] or 99
    lines = ["# C4b: soft routing on dev v2, replayed from C4's saved Jev v2 answers (free, post-hoc)", "",
             f"- Boosted pools differing from the unboosted fused top 50, by multiplier: {boost_changed}",
             f"- Soft boost used on {sum(bool(r['soft_source']) for r in rows)} questions; edition hard filter on "
             f"{sum(bool(r['filters'].get('edition')) for r in rows)}; dedupe on {sum(r['dedupe'] for r in rows)}",
             f"- Unboosted fused top 50 == C1 pool as a set: {pool_match}/{len(rows)} (the rest differ at the cut: RRF ties, see C4)", "",
             "| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | vs C1_dedupe | hit@5 lost | hit@5 gained |",
             "|---|---|---|---|---|---|---|---|"]
    summary = {}
    for v in VARIANTS:
        b = sum(rk(r, v) < rk(r, "C1") for r in ev)
        w = sum(rk(r, v) > rk(r, "C1") for r in ev)
        bd = sum(rk(r, v) < rk(r, "C1_dedupe") for r in ev)
        wd = sum(rk(r, v) > rk(r, "C1_dedupe") for r in ev)
        lost = [r["id"] for r in ev if r["C1"]["hit5"] and not r[v]["hit5"]]
        gained = [r["id"] for r in ev if r[v]["hit5"] and not r["C1"]["hit5"]]
        s = {"hit5": st.mean(r[v]["hit5"] for r in ev), "mrr": st.mean(r[v]["rr10"] for r in ev),
             "off5": st.mean(r[v]["off5"] for r in rows), "better": b, "worse": w, "better_vs_dedupe": bd,
             "worse_vs_dedupe": wd, "lost": lost, "gained": gained}
        summary[v] = s
        lines.append(f"| {v} | {s['hit5']:.2%} | {s['mrr']:.4f} | {s['off5']:.2f} | {b} / {w} "
                     f"({fmt_p(sign_test(b, w)) if b + w else '–'}) | {bd} / {wd} | {', '.join(lost) or '–'} | "
                     f"{', '.join(gained) or '–'} |")
    lines += ["", "## Watched questions (first evidence rank, top 20)", "",
              "| id | filter | " + " | ".join(VARIANTS) + " |", "|---|---|" + "---|" * len(VARIANTS)]
    for i in WATCH:
        r = next(x for x in rows if x["id"] == i)
        lines.append(f"| {i} | {json.dumps(r['filters']) if r['filters'] else '–'} | "
                     + " | ".join(str(r[v]["rank"] or ">20") for v in VARIANTS) + " |")
    changed = [r for r in rows if any(rk(r, v) != rk(r, "C1_dedupe") for v in VARIANTS if v.startswith(("rrf", "rerank", "edition")))]
    lines += ["", "## Every question where a soft variant differs from C1_dedupe", "",
              "| id | gold | filter | " + " | ".join(VARIANTS) + " |", "|---|---|---|" + "---|" * len(VARIANTS)]
    for r in changed:
        lines.append(f"| {r['id']} | {'+'.join(r['gold_types'])} | {json.dumps(r['filters']) if r['filters'] else '–'} | "
                     + " | ".join(str(r[v]["rank"] or ">20") for v in VARIANTS) + " |")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
