"""C4 / H9 Step 1: v1.3 (Jev prompt v2 + policy v2 + rulebook dedupe) on dev v2 — diagnostic, not the gate.

One Jev call per question (prompt v2, cached in the run directory; cap --budget). For each question
the pools are scored once and four variants are read off them:
  C1            no routing (served)
  v13           policy v2 filter + dedupe when P(none) >= 0.9   (what the agent serves with route=jev)
  v13_nodedupe  the same filter, no dedupe
  C1_dedupe     no filter, dedupe under the same condition
A parity check runs the real agent (route=jev, prompt v2) and requires its top 20 to equal v13's.
Also: Jev's source accuracy against the gold source type (multi-source gold = "mixed"), for prompt v1
(C3's saved answers) and v2, and the named C3 questions one by one.

  uv run python -m rag_lab.experiments.phases.phase8_agent.c4_route_v13 --run-name C4-step1-dev
"""

import argparse
import json
import statistics as st

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.nodes import AgentNodes
from rag_lab.agent.routing import JevRouter, top_label
from rag_lab.core.config import RAGConfig
from rag_lab.core.corpus import load_documents
from rag_lab.core.paths import DEFAULT_QUESTIONS, RESULTS_ROOT
from rag_lab.core.types import RetrievedChunk
from rag_lab.eval.metrics import build_gold, score_question
from rag_lab.eval.stats import fmt_p, sign_test
from rag_lab.retrieval.dedupe import dedupe_rulebook

C3_ROWS = RESULTS_ROOT / "production" / "C3-route-jev" / "rows.jsonl"
VARIANTS = ("C1", "v13", "v13_nodedupe", "C1_dedupe")
NAMED = ("q23", "q24", "n14", "n32", "n39", "n44", "n56", "n58", "n15", "n19", "n21", "q13")


def gold_label(q: dict) -> str:
    types = {s.split(":", 1)[0] for s in q["sources"]}
    return types.pop() if len(types) == 1 else "mixed"


def measure(lst, gold, gold_types) -> dict:
    m = score_question(lst, gold)
    return {"has_evidence": m["has_evidence"], "hit5": bool(m["evidence_hit@5"]), "rr10": m["rr@10"],
            "rank": m["first_evidence_rank"], "off5": sum(r.chunk.source not in gold_types for r in lst[:5]),
            "top5": [r.chunk.chunk_id for r in lst[:5]]}


def run(args, out):
    if "holdout" in str(args.questions):
        raise SystemExit("C4 Step 1 never reads the held-out test set")
    questions = [json.loads(line) for line in open(args.questions)]
    docs = load_documents({s for q in questions for s in q["sources"]})
    golds = {q["id"]: build_gold(q, docs) for q in questions}
    router = JevRouter(0.9, cache_path=out / "jev_cache.jsonl", prompt="v2")
    if router.client is None:
        raise SystemExit(f"Jev is {router.reason}")
    agent = RAGAgent(RAGConfig())
    served = RAGAgent(RAGConfig(route="jev", route_prompt="v2", route_policy="v2"), router=router)
    ret, cfg = agent.retriever, agent.cfg
    ret.search(questions[0]["question"], 5)  # warm-up
    v1 = {r["id"]: r for r in map(json.loads, open(C3_ROWS))}

    rows, spent = [], 0.0
    for q in questions:
        if spent + 0.0005 > args.budget:
            raise SystemExit(f"budget: ${spent:.5f} spent; the next call could pass ${args.budget:.2f}")
        text, gold_types = q["question"], {s.split(":", 1)[0] for s in q["sources"]}
        route = router.route(text)
        if route.get("error"):
            raise SystemExit(f"{q['id']}: Jev {route['error']}")
        spent += route.get("cost_usd", 0.0)
        flt = AgentNodes.search_filter(route)
        qvec = ret.embedder.embed_query(text, prefix=cfg.query_prefix)
        n = ret.depth(20)
        pool_c1 = ret.first_stage(qvec, text, n)
        pool_f = ret.first_stage(qvec, text, n, flt) if flt else pool_c1
        scored = {r.chunk.chunk_id: r for r in ret.rank(text, list(dict.fromkeys(pool_c1 + pool_f)), 10**6)}

        def ranked(pool, dedupe):
            best = sorted((scored[ret.chunks[i].chunk_id] for i in pool), key=lambda r: -r.score)
            best = [RetrievedChunk(rank=i + 1, score=r.score, chunk=r.chunk) for i, r in enumerate(best)]
            return (dedupe_rulebook(best)[0] if dedupe else best)[:20]

        d = bool(route.get("dedupe"))
        lists = {"C1": ranked(pool_c1, False), "v13": ranked(pool_f, d), "v13_nodedupe": ranked(pool_f, False),
                 "C1_dedupe": ranked(pool_c1, d)}
        served_top = [c.chunk.chunk_id for c in served.search(text, 20)[0]]
        src_p = route["probabilities"].get("source") or {}
        v1_p = (v1.get(q["id"], {}).get("route", {}).get("probabilities") or {}).get("source") or {}
        row = {"id": q["id"], "type": q["type"], "question": text, "gold_label": gold_label(q),
               "gold_types": sorted(gold_types), "route": route,
               "jev_v2_label": top_label(src_p), "jev_v1_label": top_label(v1_p),
               "parity": served_top == [r.chunk.chunk_id for r in lists["v13"]]}
        for v, lst in lists.items():
            row[v] = measure(lst, golds[q["id"]], gold_types)
        rows.append(row)
        print(f"{q['id']:4} {json.dumps(route['filters']):42} dedupe={d!s:5} C1 {row['C1']['rank']} v13 {row['v13']['rank']}"
              f"  parity={row['parity']}  ${spent:.5f}")
    return rows, spent


def summarize(rows, spent) -> tuple[str, dict]:
    ev = [r for r in rows if r["C1"]["has_evidence"]]
    rk = lambda r, v: r[v]["rank"] or 99
    acc = {p: sum(r[f"jev_{p}_label"][0] == r["gold_label"] for r in rows) for p in ("v1", "v2")}
    applied = [r for r in rows if r["route"]["applied"]]
    right = [r for r in applied if r["route"]["filters"]["source"] in r["gold_types"] and len(r["gold_types"]) == 1]
    wrong_conf = sorted(round(r["jev_v2_label"][1], 2) for r in applied if r not in right)
    lines = [f"# C4 Step 1 (dev v2, diagnostic): Jev prompt v2 + policy v2 + rulebook dedupe, spend ${spent:.5f}", "",
             f"- Parity (served agent top 20 = replayed v13): {sum(r['parity'] for r in rows)}/{len(rows)}",
             f"- Jev source accuracy vs gold type (multi = mixed): prompt v1 {acc['v1']}/{len(rows)}, "
             f"prompt v2 {acc['v2']}/{len(rows)}",
             f"- Filters applied {len(applied)}/{len(rows)}: {len(right)} right, {len(applied) - len(right)} wrong or multi-source"
             f" (P of wrong: {wrong_conf or '–'}); with an edition: {sum('edition' in r['route']['filters'] for r in rows)}; "
             f"dedupe on: {sum(bool(r['route'].get('dedupe')) for r in rows)}", "",
             "| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | hit@5 lost | hit@5 gained |",
             "|---|---|---|---|---|---|---|"]
    summary = {"spend_usd": spent, "parity": sum(r["parity"] for r in rows), "accuracy": acc,
               "applied": len(applied), "applied_right": len(right)}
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
    lines += ["", "## Named C3 questions", "", "| id | gold | Jev v1 → v2 source (P) | v2 filter | dedupe | C1 | C3 (v1) | v13 |",
              "|---|---|---|---|---|---|---|---|"]
    c3 = {r["id"]: r for r in map(json.loads, open(C3_ROWS))}
    for i in NAMED:
        r = next(x for x in rows if x["id"] == i)
        (l1, p1), (l2, p2) = r["jev_v1_label"], r["jev_v2_label"]
        lines.append(f"| {i} | {r['gold_label']} | {l1} {p1:.2f} → {l2} {p2:.2f} | {json.dumps(r['route']['filters']) if r['route']['filters'] else '–'} | "
                     f"{'on' if r['route'].get('dedupe') else 'off'} | "
                     f"{r['C1']['rank'] or '>20'} | {c3[i]['jev']['first_rank'] or '>20'} | {r['v13']['rank'] or '>20'} |")
    lines += ["", "## Every question where v13 differs from C1, or Jev v2 is wrong", "",
              "| id | type | gold | Jev v2 (P) | filter | dedupe | C1 | v13 | v13 no dedupe |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if rk(r, "v13") != rk(r, "C1") or r["jev_v2_label"][0] != r["gold_label"]:
            l2, p2 = r["jev_v2_label"]
            lines.append(f"| {r['id']} | {r['type']} | {r['gold_label']} | {l2} {p2:.2f} | "
                         f"{json.dumps(r['route']['filters']) if r['route']['filters'] else '–'} | {'on' if r['route'].get('dedupe') else 'off'} | "
                         f"{r['C1']['rank'] or '>20'} | {r['v13']['rank'] or '>20'} | {r['v13_nodedupe']['rank'] or '>20'} |")
    return "\n".join(lines) + "\n", summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-name", required=True)
    ap.add_argument("--questions", default=str(DEFAULT_QUESTIONS))
    ap.add_argument("--budget", type=float, default=0.05)
    args = ap.parse_args()
    out = RESULTS_ROOT / "production" / args.run_name
    out.mkdir(parents=True, exist_ok=True)
    rows, spent = run(args, out)
    summary, s = summarize(rows, spent)
    (out / "rows.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    (out / "summary.md").write_text(summary)
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    (out / "config.json").write_text(json.dumps({"args": vars(args), "config": RAGConfig(route="jev").to_dict()}, indent=2))
    print(summary)


if __name__ == "__main__":
    main()
