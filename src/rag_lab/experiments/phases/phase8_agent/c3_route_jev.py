"""C3 / H8: Jev-routed pre-retrieval filters vs C1 on dev v2 (92 questions; never holdout).

Two passes of the production agent's retrieval graph over the same questions, same day:
  C1   route="off" (the served system)
  jev  route="jev", threshold 0.9 (pre-registered), Jev responses cached in the run directory
Per question: hit@5, MRR (rr@10), first evidence rank, off-source chunks in the top 5 (a chunk whose
source type isn't one of the question's gold source types), and the route (filters, probabilities).

Refuses to start without Jev credentials (TYPESAFE_API_KEY, or CLOUDFLARE_ACCOUNT_ID +
CLOUDFLARE_API_TOKEN in .env), and stops before Jev spend would pass --budget (default $0.05).

  uv run python -m rag_lab.experiments.phases.phase8_agent.c3_route_jev --run-name C3-route-jev
"""

import argparse
import json
import statistics as st

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.routing import ROUTE_PROMPT_VERSION, JevRouter
from rag_lab.core.config import RAGConfig
from rag_lab.core.corpus import load_documents
from rag_lab.core.paths import DEFAULT_QUESTIONS, RESULTS_ROOT
from rag_lab.eval.metrics import build_gold, score_question
from rag_lab.eval.stats import fmt_p, sign_test

C1_HIT5, C1_MRR = 0.8636, 0.6946  # the C1 numbers H8 is stated against


def source_types(q: dict) -> set[str]:
    return {s.split(":", 1)[0] for s in q.get("sources") or []}


def row_for(retrieved, gold, q) -> dict:
    m = score_question(retrieved, gold)
    gold_types = source_types(q)
    top5 = [r.chunk for r in retrieved[:5]]
    return {"has_evidence": m["has_evidence"], "hit5": bool(m["evidence_hit@5"]), "rr10": m["rr@10"],
            "first_rank": m["first_evidence_rank"], "top5": [c.chunk_id for c in top5],
            "off_source_top5": sum(c.source not in gold_types for c in top5)}


def run(args, out):
    if "holdout" in str(args.questions):
        raise SystemExit("C3 never reads the held-out test set")
    questions = [json.loads(line) for line in open(args.questions)]
    docs = load_documents({s for q in questions for s in q["sources"]})
    golds = {q["id"]: build_gold(q, docs) for q in questions}

    router = JevRouter(threshold=args.threshold, cache_path=out / "jev_cache.jsonl")
    if router.client is None:
        raise SystemExit(f"Jev is {router.reason}")
    c1 = RAGAgent(RAGConfig())
    routed = RAGAgent(RAGConfig(route="jev", route_threshold=args.threshold), router=router)
    c1.retrieve(questions[0]["question"], 20)  # warm-up (models, Qdrant)

    spent, rows = 0.0, []
    for q in questions:
        if spent + 0.0005 > args.budget:
            raise SystemExit(f"budget: ${spent:.5f} spent; the next call could pass ${args.budget:.2f}")
        base = row_for(c1.retrieve(q["question"], 20), golds[q["id"]], q)
        retrieved, report = routed.search(q["question"], 20)
        route = report["route"]
        spent += route.get("cost_usd", 0.0)
        gold_types = source_types(q)
        if not route["applied"]:
            verdict = "unfiltered"
        else:
            verdict = "right" if route["filters"]["source"] in gold_types and len(gold_types) == 1 else "wrong"
        rows.append({"id": q["id"], "type": q["type"], "gold_source_types": sorted(gold_types), "c1": base,
                     "jev": row_for(retrieved, golds[q["id"]], q), "route": route, "route_verdict": verdict})
        r = rows[-1]
        print(f"{q['id']:4} {verdict:10} {json.dumps(route['filters']):42} c1 {base['first_rank']} jev "
              f"{r['jev']['first_rank']}  ${spent:.5f}")
    return rows, spent


def summarize(rows, spent, threshold) -> tuple[str, dict]:
    ev = [r for r in rows if r["c1"]["has_evidence"]]
    hit = {k: st.mean(r[k]["hit5"] for r in ev) for k in ("c1", "jev")}
    mrr = {k: st.mean(r[k]["rr10"] for r in ev) for k in ("c1", "jev")}
    off = {k: st.mean(r[k]["off_source_top5"] for r in rows) for k in ("c1", "jev")}
    rank = lambda r, k: r[k]["first_rank"] or 99
    better = sum(rank(r, "jev") < rank(r, "c1") for r in ev)
    worse = sum(rank(r, "jev") > rank(r, "c1") for r in ev)
    lost = [r["id"] for r in ev if r["c1"]["hit5"] and not r["jev"]["hit5"]]
    gained = [r["id"] for r in ev if r["jev"]["hit5"] and not r["c1"]["hit5"]]
    verdicts = {v: sum(r["route_verdict"] == v for r in rows) for v in ("right", "wrong", "unfiltered")}
    with_edition = sum(bool(r["route"]["filters"].get("edition")) for r in rows)
    lat = [r["route"]["latency_s"] for r in rows if not r["route"].get("cached")]
    criteria = {"hit5_ge_c1": hit["jev"] >= C1_HIT5, "mrr_ge_c1_plus_0.02": mrr["jev"] >= C1_MRR + 0.02,
                "fewer_off_source": off["jev"] < off["c1"]}
    verdict = {"threshold": threshold, "prompt": ROUTE_PROMPT_VERSION, "spend_usd": spent, "n": len(rows),
               "n_with_evidence": len(ev), "hit5": hit, "mrr": mrr, "off_source_top5": off, "better": better,
               "worse": worse, "lost_hit5": lost, "gained_hit5": gained, "route_verdicts": verdicts,
               "edition_filters": with_edition, "criteria": criteria, "h8_holds": all(criteria.values())}
    lines = [f"# C3: Jev-routed filters (threshold {threshold}, prompt {ROUTE_PROMPT_VERSION}) vs same-day C1, "
             f"spend ${spent:.5f}", "",
             "| run | hit@5 | MRR | off-source chunks / q in top 5 |", "|---|---|---|---|",
             f"| C1 (same day) | {hit['c1']:.2%} | {mrr['c1']:.4f} | {off['c1']:.2f} |",
             f"| Jev ≥ {threshold} | {hit['jev']:.2%} | {mrr['jev']:.4f} | {off['jev']:.2f} |", "",
             f"- Ranks vs C1 (questions with evidence): {better} better, {worse} worse, sign test {fmt_p(sign_test(better, worse))}",
             f"- hit@5 lost: {lost or 'none'}; gained: {gained or 'none'}",
             f"- Filters applied: {verdicts['right'] + verdicts['wrong']}/{len(rows)} "
             f"({verdicts['right']} right source, {verdicts['wrong']} wrong or multi-source); "
             f"with an edition: {with_edition}; unfiltered: {verdicts['unfiltered']}",
             f"- Jev latency p50 {1000 * st.median(lat):.0f} ms (uncached calls: {len(lat)})" if lat else "- Jev latency: all cached",
             "", f"**H8 criteria:** hit@5 ≥ {C1_HIT5:.2%}: {criteria['hit5_ge_c1']}; MRR ≥ {C1_MRR + 0.02:.4f}: "
             f"{criteria['mrr_ge_c1_plus_0.02']}; fewer off-source: {criteria['fewer_off_source']} → "
             f"**H8 {'holds' if verdict['h8_holds'] else 'fails'}**", "",
             "| id | type | gold source | route | filters | P(source) | C1 rank | Jev rank |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ps = r["route"].get("probabilities", {}).get("source") or {}
        top = max(ps, key=ps.get) if ps else "–"
        lines.append(f"| {r['id']} | {r['type']} | {'+'.join(r['gold_source_types'])} | {r['route_verdict']} | "
                     f"{json.dumps(r['route']['filters']) if r['route']['filters'] else '–'} | "
                     f"{top} {ps.get(top, 0):.2f} | {r['c1']['first_rank'] or '>20'} | {r['jev']['first_rank'] or '>20'} |")
    return "\n".join(lines) + "\n", verdict


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-name", required=True)
    ap.add_argument("--questions", default=str(DEFAULT_QUESTIONS))
    ap.add_argument("--threshold", type=float, default=0.9)
    ap.add_argument("--budget", type=float, default=0.05)
    args = ap.parse_args()
    out = RESULTS_ROOT / "production" / args.run_name
    out.mkdir(parents=True, exist_ok=True)
    rows, spent = run(args, out)
    summary, verdict = summarize(rows, spent, args.threshold)
    (out / "rows.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    (out / "summary.md").write_text(summary)
    (out / "verdict.json").write_text(json.dumps(verdict, indent=2))
    (out / "config.json").write_text(json.dumps({"args": vars(args), "c1": RAGConfig().to_dict(),
                                                 "jev": RAGConfig(route="jev").to_dict()}, indent=2))
    print(summary)


if __name__ == "__main__":
    main()
