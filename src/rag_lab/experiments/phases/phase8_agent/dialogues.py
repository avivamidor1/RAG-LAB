"""M1 + M2: the 18 dialogues of eval/dialogues_v1.jsonl through the agent (dev only; never holdout).

Each dialogue runs in its own thread. The earlier turns are asked for real (gpt-4.1-mini answers
them): they are the history the rewrite reads. The last turn stands for a dev v2 question
(`gold_id`) and is scored against that question's gold under three conditions:

  raw             the last message as typed, no memory: a stateless retrieve (what Phase 7 did)
  contextualized  the agent: ask(last, thread) -> rewrite -> retrieve -> generate
  oracle          the dev question itself, stateless (the single-turn system's ceiling here)

Retrieval metrics use retrieve(query, 20) for each condition's query, where the contextualized
query is the rewrite the agent actually searched. A check confirms its top 5 is the answer's top 5.
M2 (`--judge`): the contextualized answer is judged against the dev question with run_eval's
judge and rules, and compared with the oracle's stored single-turn verdict (A1-minilm, R1).

Spend is capped (`--budget`, default $0.20): the run stops before a call would pass it.

  uv run python -m rag_lab.experiments.phases.phase8_agent.dialogues --run-name M1 [--judge]
"""

import argparse
import json
import statistics as st
from collections import defaultdict

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.prompts import CONTEXTUALIZE_PROMPT_VERSION
from rag_lab.core.config import RAGConfig
from rag_lab.core.corpus import load_documents
from rag_lab.core.llm import make_llm
from rag_lab.core.paths import EVAL_DIR, RESULTS_ROOT
from rag_lab.eval.compare import load_answers
from rag_lab.eval.judge import JUDGE_MODEL, JUDGE_PROMPT_VERSION, apply_rules, judge
from rag_lab.eval.metrics import build_gold, score_question
from rag_lab.eval.stats import fmt_p, grounded_points, sign_test

DIALOGUES = EVAL_DIR / "dialogues_v1.jsonl"
ORACLE_ANSWERS = RESULTS_ROOT / "phase4_rerank" / "A1-minilm"
DEPENDENT = ("coreference", "ellipsis", "cross_source")


class Budget:
    def __init__(self, limit: float):
        self.limit, self.spent = limit, 0.0

    def add(self, usd: float) -> None:
        self.spent += usd

    def check(self, next_usd: float) -> None:
        if self.spent + next_usd > self.limit:
            raise SystemExit(f"budget: ${self.spent:.4f} spent, next step ~${next_usd:.4f} would pass ${self.limit:.2f}")


def metric_row(retrieved, gold) -> dict:
    m = score_question(retrieved, gold)
    return {"hit5": bool(m["evidence_hit@5"]), "rr10": m["rr@10"], "first_rank": m["first_evidence_rank"],
            "top5": [r.chunk.chunk_id for r in retrieved[:5]]}


def turn_cost(ans) -> float:
    return sum(c.get("cost_usd", 0.0) for c in ans.info["llm_calls"])


def run(args) -> list[dict]:
    if "holdout" in str(args.dialogues) or "holdout" in str(args.questions):
        raise SystemExit("the dialogue eval never reads the held-out test set")
    dialogues = [json.loads(line) for line in open(args.dialogues)][: args.limit]
    questions = {q["id"]: q for q in map(json.loads, open(args.questions))}
    used = [questions[d["gold_id"]] for d in dialogues]
    docs = load_documents({s for q in used for s in q["sources"]})
    golds = {q["id"]: build_gold(q, docs) for q in used}
    oracle_verdicts = (load_answers(ORACLE_ANSWERS) or ({}, ""))[0]
    hand = ORACLE_ANSWERS / "hand_grades.jsonl"
    for g in (map(json.loads, open(hand)) if hand.exists() else []):
        if g["id"] in oracle_verdicts:
            oracle_verdicts[g["id"]] = {**oracle_verdicts[g["id"]], "correctness": g["correctness"]}

    agent = RAGAgent(RAGConfig(), fake_llm=args.fake_llm)
    judge_llm = make_llm(fake=args.fake_llm) if args.judge else None
    budget = Budget(args.budget)
    agent.retrieve(dialogues[0]["turns"][0], 20)  # warm-up
    rows = []
    for d in dialogues:
        q, gold = questions[d["gold_id"]], golds[d["gold_id"]]
        *earlier, last = d["turns"]
        thread, history = None, []
        for t in earlier:
            budget.check(0.003)
            ans, thread = agent.ask(t, thread)
            budget.add(turn_cost(ans))
            history.append({"q": t, "search_query": ans.info["search_query"], "rewritten": ans.info["rewritten"],
                            "answer": ans.text})
        budget.check(0.003 + (0.008 if args.judge else 0))
        ans, _ = agent.ask(last, thread)
        budget.add(turn_cost(ans))
        rewrite = next((c for c in ans.info["llm_calls"] if c.get("node") == "contextualize"), {})
        ctx = metric_row(agent.retrieve(ans.info["search_query"], 20), gold)
        row = {"id": d["id"], "kind": d["kind"], "gold_id": d["gold_id"], "turns": d["turns"], "history": history,
               "search_query": ans.info["search_query"], "rewritten": ans.info["rewritten"],
               "rewrite": {"latency_s": rewrite.get("latency_s"), "cost_usd": rewrite.get("cost_usd"),
                           "error": rewrite.get("error")},
               "raw": metric_row(agent.retrieve(last, 20), gold), "contextualized": ctx,
               "oracle": metric_row(agent.retrieve(q["question"], 20), gold),
               "answer_top5_matches": [r.chunk.chunk_id for r in ans.retrieved] == ctx["top5"],
               "answer": ans.text, "cited": ans.cited_chunk_ids, "invalid_citations": ans.invalid_citations,
               "wall_s": ans.info["wall_s"]}
        if args.judge:
            sources_text = ans.messages[-1]["content"]
            llm_verdict, jres = judge(judge_llm, q, ans.text, sources_text, model=args.judge_model)
            verdict, rule = apply_rules(q, ans.text, llm_verdict)
            budget.add(jres.cost_usd)
            row["verdict"] = verdict.model_dump()
            row["judge"] = {"model": jres.model, "prompt": JUDGE_PROMPT_VERSION, "cost": jres.cost_usd, "rule": rule}
            row["oracle_verdict"] = oracle_verdicts.get(d["gold_id"])
        rows.append(row)
        print(f"{d['id']} {d['kind']:13} raw {row['raw']['first_rank']} ctx {ctx['first_rank']} "
              f"oracle {row['oracle']['first_rank']}  ${budget.spent:.4f}  {ans.info['search_query'][:70]!r}")
    return rows, budget.spent


def pct(xs) -> str:
    xs = list(xs)
    return f"{sum(xs) / len(xs):.0%}" if xs else "–"


def summarize(rows: list[dict], spent: float, judged: bool) -> str:
    dep = [r for r in rows if r["kind"] in DEPENDENT]
    sw = [r for r in rows if r["kind"] == "topic_switch"]
    lines = [f"# Dialogues: {len(rows)} (contextualize prompt {CONTEXTUALIZE_PROMPT_VERSION}), spend ${spent:.4f}", "",
             "| kind | n | raw hit@5 | contextualized hit@5 | oracle hit@5 | raw MRR | ctx MRR | oracle MRR |",
             "|---|---|---|---|---|---|---|---|"]
    by_kind = defaultdict(list)
    for r in rows:
        by_kind[r["kind"]].append(r)
    for name, rs in [*sorted(by_kind.items()), ("dependent (all but topic switch)", dep), ("all", rows)]:
        lines.append(f"| {name} | {len(rs)} | " + " | ".join(pct(r[c]["hit5"] for r in rs) for c in ("raw", "contextualized", "oracle"))
                     + " | " + " | ".join(f"{st.mean(r[c]['rr10'] for r in rs):.2f}" for c in ("raw", "contextualized", "oracle")) + " |")
    w = sum(r["contextualized"]["hit5"] and not r["raw"]["hit5"] for r in dep)
    l_ = sum(r["raw"]["hit5"] and not r["contextualized"]["hit5"] for r in dep)
    gap = [r["oracle"]["hit5"] - r["contextualized"]["hit5"] for r in dep]
    lat = [r["rewrite"]["latency_s"] for r in rows if r["rewrite"]["latency_s"]]
    cost = [r["rewrite"]["cost_usd"] for r in rows if r["rewrite"]["cost_usd"]]
    lines += ["", f"- Dependent dialogues, contextualized vs raw on hit@5: {w} wins, {l_} losses, sign test {fmt_p(sign_test(w, l_))}",
              f"- Contextualized vs oracle hit@5 gap (dependent): {100 * st.mean(gap):+.0f} points" if gap else "",
              f"- Topic switches: top 5 changed by the rewrite on {sum(r['contextualized']['top5'] != r['oracle']['top5'] for r in sw)}"
              f"/{len(sw)}; hit@5 lost vs oracle on {sum(r['oracle']['hit5'] and not r['contextualized']['hit5'] for r in sw)}",
              f"- Rewrites: {sum(r['rewritten'] for r in rows)}/{len(rows)} changed the message; latency p50 "
              f"{1000 * st.median(lat):.0f} ms; cost per rewrite ${st.mean(cost):.5f}" if lat else "- Rewrites: none timed",
              f"- Answer top 5 = scored contextualized top 5: {sum(r['answer_top5_matches'] for r in rows)}/{len(rows)}", ""]
    if judged:
        ctx_pts = [grounded_points(r["verdict"]) for r in rows]
        orc = [r for r in rows if r.get("oracle_verdict")]
        lines += ["## M2: answers to the last turn (judge " + JUDGE_MODEL + ", prompt " + JUDGE_PROMPT_VERSION + ")", "",
                  f"- Contextualized grounded: {st.mean(ctx_pts):.1%} on {len(rows)}; dependent "
                  + (f"{st.mean(grounded_points(r['verdict']) for r in dep):.1%}" if dep else "–") + "; topic switch "
                  + (f"{st.mean(grounded_points(r['verdict']) for r in sw):.1%}" if sw else "–"),
                  f"- Oracle (stored single-turn R1 verdicts, A1-minilm) on the same {len(orc)}: "
                  f"{st.mean(grounded_points(r['oracle_verdict']) for r in orc):.1%}",
                  f"- Faithful: contextualized {pct(r['verdict']['faithfulness'] == 'faithful' for r in rows)}, "
                  f"oracle {pct(r['oracle_verdict']['faithfulness'] == 'faithful' for r in orc)}", "",
                  "| dialogue | kind | ctx correctness | ctx faithful | oracle correctness |", "|---|---|---|---|---|"]
        lines += [f"| {r['id']} | {r['kind']} | {r['verdict']['correctness']} | {r['verdict']['faithfulness']} | "
                  f"{(r.get('oracle_verdict') or {}).get('correctness', '–')} |" for r in rows]
    lines += ["", "## Per dialogue", "", "| id | kind | raw rank | ctx rank | oracle rank | rewrite |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['kind']} | {r['raw']['first_rank'] or '>20'} | {r['contextualized']['first_rank'] or '>20'} | "
              f"{r['oracle']['first_rank'] or '>20'} | {r['search_query'].replace('|', '/')} |" for r in rows]
    return "\n".join(x for x in lines if x is not None) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-name", required=True)
    ap.add_argument("--dialogues", default=str(DIALOGUES))
    ap.add_argument("--questions", default=str(EVAL_DIR / "questions_v2.jsonl"))
    ap.add_argument("--judge", action="store_true", help="M2: judge the last-turn answers (gpt-4.1)")
    ap.add_argument("--judge-model", default=JUDGE_MODEL)
    ap.add_argument("--budget", type=float, default=0.20, help="stop before spending more than this (USD)")
    ap.add_argument("--fake-llm", action="store_true")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    rows, spent = run(args)
    out = RESULTS_ROOT / "production" / args.run_name
    out.mkdir(parents=True, exist_ok=True)
    (out / "dialogues.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    summary = summarize(rows, spent, args.judge)
    (out / "summary.md").write_text(summary)
    (out / "config.json").write_text(json.dumps({"args": {k: str(v) for k, v in vars(args).items()},
                                                 "config": RAGConfig().to_dict(),
                                                 "contextualize_prompt": CONTEXTUALIZE_PROMPT_VERSION}, indent=2))
    print(summary)


if __name__ == "__main__":
    main()
