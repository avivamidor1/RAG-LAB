"""C6: the H9 final served default, dedupe "auto" with route off, vs C1 (dedupe off). dev v2, free (no API).

"auto" collapses cross-edition rulebook copies unless the query names an edition, a year or a version
change (dedupe.names_edition); C4b/C5 gated dedupe on Jev's P(none) instead. Both arms are real served
searches (RAGAgent.search). Reported after the decision, as a check that the Jev-free gate isn't worse.

  uv run python -m rag_lab.experiments.phases.phase8_agent.c6_dedupe_default
"""

import json
import statistics as st

from rag_lab.agent.graph import RAGAgent
from rag_lab.core.config import RAGConfig
from rag_lab.core.corpus import load_documents
from rag_lab.core.paths import DEFAULT_QUESTIONS, RESULTS_ROOT
from rag_lab.eval.metrics import build_gold, score_question
from rag_lab.eval.stats import fmt_p, sign_test

OUT = RESULTS_ROOT / "production" / "C6-dedupe-default"


def main() -> None:
    questions = [json.loads(line) for line in open(DEFAULT_QUESTIONS)]
    docs = load_documents({s for q in questions for s in q["sources"]})
    golds = {q["id"]: build_gold(q, docs) for q in questions}
    arms = {"C1": RAGAgent(RAGConfig(dedupe="off")), "auto": RAGAgent(RAGConfig())}
    for a in arms.values():
        a.search(questions[0]["question"], 5)
    rows = []
    for q in questions:
        gold_types = {s.split(":", 1)[0] for s in q["sources"]}
        row = {"id": q["id"], "type": q["type"]}
        for name, agent in arms.items():
            chunks, report = agent.search(q["question"], 20)
            m = score_question(chunks, golds[q["id"]])
            row[name] = {"has_evidence": m["has_evidence"], "hit5": bool(m["evidence_hit@5"]), "rr10": m["rr@10"],
                         "rank": m["first_evidence_rank"], "off5": sum(c.chunk.source not in gold_types for c in chunks[:5]),
                         "dedupe": report["dedupe"]["on"], "collapsed": len(report["dedupe"]["collapsed"])}
        rows.append(row)
    ev = [r for r in rows if r["C1"]["has_evidence"]]
    rk = lambda r, v: r[v]["rank"] or 99
    b, w = sum(rk(r, "auto") < rk(r, "C1") for r in ev), sum(rk(r, "auto") > rk(r, "C1") for r in ev)
    lines = ["# C6: served default dedupe=auto (route off) vs C1, dev v2, free", "",
             f"- dedupe on for {sum(r['auto']['dedupe'] for r in rows)}/{len(rows)} questions; "
             f"skipped (edition/year/version cue) on {sum(not r['auto']['dedupe'] for r in rows)}", "",
             "| arm | hit@5 | MRR | off-source / q |", "|---|---|---|---|"]
    for v in ("C1", "auto"):
        lines.append(f"| {v} | {st.mean(r[v]['hit5'] for r in ev):.2%} | {st.mean(r[v]['rr10'] for r in ev):.4f} | "
                     f"{st.mean(r[v]['off5'] for r in rows):.2f} |")
    lines += ["", f"- better / worse vs C1: {b} / {w} ({fmt_p(sign_test(b, w)) if b + w else '–'})",
              f"- hit@5 lost: {', '.join(r['id'] for r in ev if r['C1']['hit5'] and not r['auto']['hit5']) or '–'}; "
              f"gained: {', '.join(r['id'] for r in ev if r['auto']['hit5'] and not r['C1']['hit5']) or '–'}",
              "- changed ranks: " + (", ".join(f"{r['id']} {r['C1']['rank'] or '>20'}→{r['auto']['rank'] or '>20'}"
                                               for r in ev if rk(r, 'auto') != rk(r, 'C1')) or "–")]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (OUT / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
