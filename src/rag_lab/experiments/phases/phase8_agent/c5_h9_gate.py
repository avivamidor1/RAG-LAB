"""C5 / H9 Step 2: the gate. Frozen v1.3 (Jev prompt v2, policy "edition", rulebook dedupe) vs same-day C1
on the fresh blind set eval/blind_v3/questions.jsonl. Run ONCE.

- Refuses the held-out test set, a questions file whose sha256 isn't the committed one (--sha256), and an
  existing run directory (a second run would be a second look).
- v13 is what the served agent returns (route="jev", route_policy="edition"); C1 is the served retriever
  without routing. Both are real searches, not replays.
- Reported, not gating (replayed from the same Jev answers and pools): C1 + dedupe, edition filter without
  dedupe, and the v2 hard source filter.
- Gate (LAB_NOTES, "H9 locked for Step 2"): 1 zero hit@5 regressions; 2 worse <= better; 3 MRR >= C1;
  4 off-source <= C1 + dedupe (amended; the original "<= C1" is reported too); 5 MRR > C1 or off-source < C1.

  uv run python -m rag_lab.experiments.phases.phase8_agent.c5_h9_gate --run-name C5-h9-gate --sha256 <hash>
"""

import argparse
import hashlib
import json
import statistics as st

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.nodes import AgentNodes
from rag_lab.agent.routing import JevRouter, decide_v2
from rag_lab.core.config import RAGConfig
from rag_lab.core.corpus import load_documents
from rag_lab.core.paths import RESULTS_ROOT, ROOT
from rag_lab.core.types import RetrievedChunk
from rag_lab.eval.metrics import build_gold, score_question
from rag_lab.eval.stats import fmt_p, sign_test
from rag_lab.retrieval.dedupe import dedupe_rulebook

BLIND = ROOT / "eval" / "blind_v3" / "questions.jsonl"
VARIANTS = ("C1", "v13", "C1_dedupe", "edition_nodedupe", "v2_hard")


def measure(lst, gold, gold_types) -> dict:
    m = score_question(lst, gold)
    return {"has_evidence": m["has_evidence"], "hit5": bool(m["evidence_hit@5"]), "rr10": m["rr@10"],
            "rank": m["first_evidence_rank"], "off5": sum(r.chunk.source not in gold_types for r in lst[:5]),
            "top5": [r.chunk.chunk_id for r in lst[:5]]}


def run(args, out, questions):
    docs = load_documents({s for q in questions for s in q["sources"]})
    golds = {q["id"]: build_gold(q, docs) for q in questions}
    router = JevRouter(0.9, cache_path=out / "jev_cache.jsonl", prompt="v2", policy="edition")
    if router.client is None:
        raise SystemExit(f"Jev is {router.reason}")
    base = RAGAgent(RAGConfig())
    served = RAGAgent(RAGConfig(route="jev", route_prompt="v2", route_policy="edition"), router=router)
    ret, cfg = base.retriever, base.cfg
    ret.search(questions[0]["question"], 5)  # warm-up

    rows, spent = [], 0.0
    for q in questions:
        if spent + 0.0005 > args.budget:
            raise SystemExit(f"budget: ${spent:.5f} spent; the next call could pass ${args.budget:.2f}")
        text, gold_types = q["question"], {s.split(":", 1)[0] for s in q["sources"]}
        c1 = ret.search(text, 20).retrieved
        v13, report = served.search(text, 20)
        route = report["route"]
        if route.get("error"):
            raise SystemExit(f"{q['id']}: Jev {route['error']}")
        spent += route.get("cost_usd", 0.0)
        hard = decide_v2({"source": {"probabilities": route["probabilities"].get("source") or {}},
                          "edition": {"probabilities": route["probabilities"].get("edition") or {}}}, 0.9)
        # replayed ablations from one scoring of every pool
        qvec = ret.embedder.embed_query(text, prefix=cfg.query_prefix)
        n = ret.depth(20)
        pool_c1 = ret.first_stage(qvec, text, n)
        pool_ed = ret.first_stage(qvec, text, n, AgentNodes.search_filter(route)) if route["filters"] else pool_c1
        pool_hard = ret.first_stage(qvec, text, n, AgentNodes.search_filter(hard)) if hard["filters"] else pool_c1
        scored = {r.chunk.chunk_id: r for r in ret.rank(text, list(dict.fromkeys(pool_c1 + pool_ed + pool_hard)), 10**6)}

        def ranked(pool, dedupe):
            best = sorted((scored[ret.chunks[i].chunk_id] for i in pool), key=lambda r: -r.score)
            best = [RetrievedChunk(rank=i + 1, score=r.score, chunk=r.chunk) for i, r in enumerate(best)]
            return (dedupe_rulebook(best)[0] if dedupe else best)[:20]

        d = bool(route.get("dedupe"))
        lists = {"C1": c1, "v13": v13, "C1_dedupe": ranked(pool_c1, d), "edition_nodedupe": ranked(pool_ed, False),
                 "v2_hard": ranked(pool_hard, d)}
        row = {"id": q["id"], "type": q["type"], "answerability": q["answerability"], "gold_types": sorted(gold_types),
               "filters": route["filters"], "dedupe": d, "v2_filters": hard["filters"], "route": route,
               "route_ms": round(1000 * report.get("route_s", 0.0), 1)}
        for v, lst in lists.items():
            row[v] = measure(lst, golds[q["id"]], gold_types)
        rows.append(row)
        print(f"{q['id']:4} {json.dumps(route['filters']):40} dedupe={d!s:5} C1 {row['C1']['rank']} v13 {row['v13']['rank']}  ${spent:.5f}")
    return rows, spent


def summarize(rows, spent, sha) -> tuple[str, dict]:
    ev = [r for r in rows if r["C1"]["has_evidence"]]
    rk = lambda r, v: r[v]["rank"] or 99
    stats = {}
    for v in VARIANTS:
        b = sum(rk(r, v) < rk(r, "C1") for r in ev)
        w = sum(rk(r, v) > rk(r, "C1") for r in ev)
        stats[v] = {"hit5": st.mean(r[v]["hit5"] for r in ev), "mrr": st.mean(r[v]["rr10"] for r in ev),
                    "off5": st.mean(r[v]["off5"] for r in rows), "better": b, "worse": w,
                    "lost": [r["id"] for r in ev if r["C1"]["hit5"] and not r[v]["hit5"]],
                    "gained": [r["id"] for r in ev if r[v]["hit5"] and not r["C1"]["hit5"]]}
    s, c1, cd = stats["v13"], stats["C1"], stats["C1_dedupe"]
    rules = {"1 zero hit@5 regressions": not s["lost"],
             "2 worse <= better": s["worse"] <= s["better"],
             "3 MRR >= C1": s["mrr"] >= c1["mrr"],
             "4 off-source <= C1 + dedupe (amended)": s["off5"] <= cd["off5"],
             "5 MRR > C1 or off-source < C1": s["mrr"] > c1["mrr"] or s["off5"] < c1["off5"]}
    original4 = s["off5"] <= c1["off5"]
    passed = all(rules.values())
    applied = [r for r in rows if r["filters"]]
    lines = [f"# C5 / H9 Step 2: frozen v1.3 vs C1 on blind_v3 (sha256 {sha[:12]}), Jev spend ${spent:.5f}", "",
             f"- {len(rows)} questions, {len(ev)} with evidence. Edition filters applied {len(applied)} "
             f"(right source and edition in gold: {sum(r['filters']['source'] in r['gold_types'] for r in applied)}); "
             f"dedupe on {sum(r['dedupe'] for r in rows)}",
             f"- Jev latency median {st.median(r['route_ms'] or 0 for r in rows):.0f} ms", "",
             "| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | hit@5 lost | hit@5 gained |",
             "|---|---|---|---|---|---|---|"]
    for v in VARIANTS:
        x = stats[v]
        lines.append(f"| {v}{' (gated)' if v == 'v13' else ''} | {x['hit5']:.2%} | {x['mrr']:.4f} | {x['off5']:.2f} | "
                     f"{x['better']} / {x['worse']} ({fmt_p(sign_test(x['better'], x['worse'])) if x['better'] + x['worse'] else '–'}) | "
                     f"{', '.join(x['lost']) or '–'} | {', '.join(x['gained']) or '–'} |")
    lines += ["", "## Gate", ""] + [f"- {'PASS' if ok else 'FAIL'}: rule {k}" for k, ok in rules.items()]
    lines += [f"- (original rule 4, off-source <= C1: {'PASS' if original4 else 'FAIL'}; "
              f"{s['off5']:.2f} vs {c1['off5']:.2f})", "",
              f"**Verdict: {'PASS' if passed else 'FAIL'}**" + (" (passes only under the amended rule 4)"
                                                                 if passed and not original4 else ""), "",
              "## Questions where any variant differs from C1", "",
              "| id | type | gold | edition filter | v2 filter | dedupe | " + " | ".join(VARIANTS) + " |",
              "|---|---|---|---|---|---|" + "---|" * len(VARIANTS)]
    for r in rows:
        if any(rk(r, v) != rk(r, "C1") for v in VARIANTS):
            lines.append(f"| {r['id']} | {r['type']} | {'+'.join(r['gold_types'])} | {json.dumps(r['filters']) if r['filters'] else '–'} | "
                         f"{json.dumps(r['v2_filters']) if r['v2_filters'] else '–'} | {'on' if r['dedupe'] else 'off'} | "
                         + " | ".join(str(r[v]["rank"] or ">20") for v in VARIANTS) + " |")
    return "\n".join(lines) + "\n", {"stats": stats, "rules": rules, "original_rule4": original4, "pass": passed,
                                     "spend_usd": spent, "questions_sha256": sha}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-name", required=True)
    ap.add_argument("--questions", default=str(BLIND))
    ap.add_argument("--sha256", required=True, help="the committed sha256 of the questions file")
    ap.add_argument("--budget", type=float, default=0.05)
    ap.add_argument("--seed-cache", help="dry runs only: start from a saved Jev cache (e.g. C4's, on dev)")
    args = ap.parse_args()
    if "holdout" in args.questions or (args.seed_cache and "blind_v3" in args.questions):
        raise SystemExit("never the held-out test set; and the real gate starts with an empty Jev cache")
    raw = open(args.questions, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != args.sha256:
        raise SystemExit(f"sha256 {sha[:12]} != committed {args.sha256[:12]}")
    out = RESULTS_ROOT / "production" / args.run_name
    if out.exists():
        raise SystemExit(f"{out} exists: the gate runs once")
    out.mkdir(parents=True)
    if args.seed_cache:
        (out / "jev_cache.jsonl").write_bytes(open(args.seed_cache, "rb").read())
    questions = [json.loads(line) for line in raw.decode().splitlines() if line.strip()]
    rows, spent = run(args, out, questions)
    summary, s = summarize(rows, spent, sha)
    (out / "rows.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    (out / "summary.md").write_text(summary)
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    (out / "config.json").write_text(json.dumps({"args": vars(args), "questions_sha256": sha,
                                                 "config": RAGConfig(route="jev", route_policy="edition").to_dict()}, indent=2))
    print(summary)


if __name__ == "__main__":
    main()
