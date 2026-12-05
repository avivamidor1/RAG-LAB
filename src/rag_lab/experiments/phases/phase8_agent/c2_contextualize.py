"""C2 / H7: contextualize prompt v1 vs v2 on identical history (dev only; never holdout).

For each dialogue the earlier turns are answered once by the served agent (v1):
  - d01-d18 reuse the stored M1 history (results/production/M1-M2, free);
  - d19-d30 (the blind set) are asked now, and their history is cached in the run directory.
Then the last turn is rewritten by v1 and by v2 on that same history (gpt-4.1-mini, temperature 0),
each rewrite is retrieved (free) and scored against the dialogue's dev v2 question, as in M1.
Only the last-turn rewrite differs between the two arms.

Spend is capped (--budget, default $0.05): the run stops before a call would pass it.

  uv run python -m rag_lab.experiments.phases.phase8_agent.c2_contextualize --run-name C2-contextualize-v2
"""

import argparse
import json
import statistics as st

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.prompts import contextualize_messages
from rag_lab.core.config import RAGConfig
from rag_lab.core.corpus import load_documents
from rag_lab.core.paths import EVAL_DIR, RESULTS_ROOT
from rag_lab.eval.metrics import build_gold
from rag_lab.eval.stats import fmt_p, sign_test
from rag_lab.experiments.phases.phase8_agent.dialogues import DEPENDENT, Budget, metric_row, turn_cost

STORED_M1 = RESULTS_ROOT / "production" / "M1-M2" / "dialogues.jsonl"
SETS = {"dev-v1 (d01-d18, in-sample for v2)": EVAL_DIR / "dialogues_v1.jsonl",
        "blind (d19-d30, decides H7)": EVAL_DIR / "dialogues_v2.jsonl"}
VERSIONS = ("v1", "v2")


def history_for(d: dict, stored: dict, cache: dict, agent: RAGAgent, budget: Budget) -> list[dict]:
    if d["id"] in stored:
        return [{"question": h["q"], "answer": h["answer"]} for h in stored[d["id"]]["history"]]
    if d["id"] in cache:
        return cache[d["id"]]
    thread = None
    for t in d["turns"][:-1]:
        budget.check(0.003)
        ans, thread = agent.ask(t, thread)
        budget.add(turn_cost(ans))
    cache[d["id"]] = [{"question": t["question"], "answer": t["answer"]} for t in agent.history(thread)]
    return cache[d["id"]]


def run(args, out) -> tuple[list[dict], float]:
    stored = {r["id"]: r for r in map(json.loads, open(STORED_M1))}
    cache_file = out / "history_cache.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    questions = {q["id"]: q for q in map(json.loads, open(EVAL_DIR / "questions_v2.jsonl"))}
    dialogues = [(name, json.loads(line)) for name, path in SETS.items() for line in open(path)]
    used = [questions[d["gold_id"]] for _, d in dialogues]
    docs = load_documents({s for q in used for s in q["sources"]})
    golds = {q["id"]: build_gold(q, docs) for q in used}

    cfg = RAGConfig()
    agent = RAGAgent(cfg, fake_llm=args.fake_llm)
    budget = Budget(args.budget)
    rows = []
    for set_name, d in dialogues:
        gold, last = golds[d["gold_id"]], d["turns"][-1]
        turns = history_for(d, stored, cache, agent, budget)
        cache_file.write_text(json.dumps(cache, indent=1, ensure_ascii=False))
        row = {"set": set_name, "id": d["id"], "kind": d["kind"], "gold_id": d["gold_id"], "last": last,
               "history_from": "stored M1" if d["id"] in stored else "generated (v1 agent)",
               "oracle": metric_row(agent.retrieve(questions[d["gold_id"]]["question"], 20), gold)}
        for v in VERSIONS:
            budget.check(0.001)
            res = agent.llm.chat(contextualize_messages(last, turns, cfg.history_turns, v),
                                 model=cfg.contextualize_model, temperature=0.0, max_tokens=120)
            budget.add(res.cost_usd)
            query = res.text.strip() or last
            row[v] = {"query": query, "cost_usd": res.cost_usd, "latency_s": res.latency_s,
                      **metric_row(agent.retrieve(query, 20), gold)}
        if d["id"] in stored:
            row["v1_matches_stored_rewrite"] = row["v1"]["query"] == stored[d["id"]]["search_query"]
        rows.append(row)
        print(f"{d['id']} {d['kind']:13} v1 {row['v1']['first_rank']} v2 {row['v2']['first_rank']} "
              f"oracle {row['oracle']['first_rank']}  ${budget.spent:.4f}  {row['v2']['query'][:70]!r}")
    return rows, budget.spent


def pct(xs) -> str:
    xs = list(xs)
    return f"{sum(xs) / len(xs):.0%}" if xs else "–"


def summarize(rows: list[dict], spent: float) -> tuple[str, dict]:
    lines = [f"# C2: contextualize v1 vs v2 on identical history, spend ${spent:.4f}", ""]
    verdict = {}
    for set_name in SETS:
        rs = [r for r in rows if r["set"] == set_name]
        dep = [r for r in rs if r["kind"] in DEPENDENT]
        sw = [r for r in rs if r["kind"] == "topic_switch"]
        w = sum(r["v2"]["hit5"] and not r["v1"]["hit5"] for r in dep)
        l_ = sum(r["v1"]["hit5"] and not r["v2"]["hit5"] for r in dep)
        d_hit = 100 * (st.mean(r["v2"]["hit5"] for r in dep) - st.mean(r["v1"]["hit5"] for r in dep))
        sw_lost = sum(r["v1"]["hit5"] and not r["v2"]["hit5"] for r in sw)
        verdict[set_name] = {"dependent_n": len(dep), "dependent_hit5_v1": st.mean(r["v1"]["hit5"] for r in dep),
                             "dependent_hit5_v2": st.mean(r["v2"]["hit5"] for r in dep), "delta_points": d_hit,
                             "wins": w, "losses": l_, "topic_switch_hits_lost": sw_lost,
                             "h7_criterion_met": d_hit >= 10 and sw_lost == 0}
        lines += [f"## {set_name}", "", "| subset | n | v1 hit@5 | v2 hit@5 | oracle hit@5 | v1 MRR | v2 MRR | oracle MRR |",
                  "|---|---|---|---|---|---|---|---|"]
        for name, sub in (("dependent", dep), ("topic switch", sw), ("all", rs)):
            lines.append(f"| {name} | {len(sub)} | " + " | ".join(pct(r[c]["hit5"] for r in sub) for c in ("v1", "v2", "oracle"))
                         + " | " + " | ".join(f"{st.mean(r[c]['rr10'] for r in sub):.2f}" for c in ("v1", "v2", "oracle")) + " |")
        lines += ["", f"- Dependent, v2 vs v1 on hit@5: {d_hit:+.0f} points; {w} wins, {l_} losses, sign test {fmt_p(sign_test(w, l_))}",
                  f"- Topic switches: hit@5 lost by v2 vs v1 on {sw_lost}/{len(sw)}; query changed vs the message on "
                  f"v1 {sum(r['v1']['query'] != r['last'] for r in sw)}, v2 {sum(r['v2']['query'] != r['last'] for r in sw)}"]
        if any("v1_matches_stored_rewrite" in r for r in rs):
            lines.append(f"- v1 re-run = stored M1 rewrite: {sum(r['v1_matches_stored_rewrite'] for r in rs)}/{len(rs)}")
        lines += ["", "| id | kind | v1 rank | v2 rank | oracle rank | v1 query | v2 query |", "|---|---|---|---|---|---|---|"]
        lines += [f"| {r['id']} | {r['kind']} | {r['v1']['first_rank'] or '>20'} | {r['v2']['first_rank'] or '>20'} | "
                  f"{r['oracle']['first_rank'] or '>20'} | {r['v1']['query'].replace('|', '/')} | {r['v2']['query'].replace('|', '/')} |"
                  for r in rs]
        lines.append("")
    cost = [r[v]["cost_usd"] for r in rows for v in VERSIONS]
    lat = [r[v]["latency_s"] for r in rows for v in VERSIONS]
    lines.append(f"Rewrites: {len(cost)}, mean cost ${st.mean(cost):.5f}, latency p50 {1000 * st.median(lat):.0f} ms")
    return "\n".join(lines) + "\n", verdict


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-name", required=True)
    ap.add_argument("--budget", type=float, default=0.05)
    ap.add_argument("--fake-llm", action="store_true")
    args = ap.parse_args()
    out = RESULTS_ROOT / "production" / args.run_name
    out.mkdir(parents=True, exist_ok=True)
    rows, spent = run(args, out)
    summary, verdict = summarize(rows, spent)
    (out / "rows.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    (out / "summary.md").write_text(summary)
    (out / "verdict.json").write_text(json.dumps({"spend_usd": spent, **verdict}, indent=2))
    (out / "config.json").write_text(json.dumps({"args": vars(args), "config": RAGConfig().to_dict(),
                                                 "versions": VERSIONS}, indent=2))
    print(summary)


if __name__ == "__main__":
    main()
