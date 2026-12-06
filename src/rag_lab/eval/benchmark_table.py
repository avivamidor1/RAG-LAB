"""The README benchmark table, generated from results/ (never typed by hand).

  uv run python -m rag_lab.eval.benchmark_table            # rewrite the table in README.md
  uv run python -m rag_lab.eval.benchmark_table --check    # exit 1 if README.md is stale (a test runs this)

Per phase, the canonical run (the adopted system of that phase) on dev v2 and on the held-out test
set:
  hit@5, MRR@10   per-question metrics stored in retrieval.jsonl, over questions with evidence.
                  Only runs scored with the union-coverage ruler are accepted (their rows carry
                  `first_evidence_rank_single`); older runs raise an error instead of mixing rulers.
  Grounded        mean grounded points (correct 1, partial 0.5, only if fully faithful), graded with
                  the current judge prompt; approved hand grades (hand_grades.jsonl) override the
                  judge's correctness, and the cell is marked with "ʰ".
  Faithful        share of answers the judge rated fully faithful.
  p50             retrieval latency per question (warm, this machine), from retrieval.jsonl.
A cell with no run shows "—" and a footnote says why.
"""

import argparse
import json
import re
import statistics as st
import sys
from dataclasses import dataclass, field
from pathlib import Path

from rag_lab.core.paths import RESULTS_ROOT, ROOT
from rag_lab.eval.compare import load_answers
from rag_lab.eval.stats import grounded_points

README = ROOT / "README.md"
BEGIN, END = "<!-- benchmark-table:begin -->", "<!-- benchmark-table:end -->"


@dataclass(frozen=True)
class Cell:
    retrieval: str | None  # results/<phase>/<run>
    answers: str | None = None
    note: str = ""  # why a part is missing or borrowed


@dataclass(frozen=True)
class Row:
    phase: int
    system: str
    dev: Cell
    test: Cell
    notes: list[str] = field(default_factory=list)


ROWS = [
    Row(1, "Dense baseline: bge-small, fixed 400-token windows",
        Cell("phase1_baseline/v2-P1-latency", None, "no dev v2 answer eval (optional run D1 skipped)"),
        Cell("phase1_baseline/test-P1-union", "phase1_baseline/test-P1")),
    Row(2, "+ BM25, hybrid RRF (k=60, top 50 each)",
        Cell("phase2_hybrid/v2-P2-latency", None, "no dev v2 answer eval (optional run D1 skipped)"),
        Cell("phase2_hybrid/test-P2-union", "phase2_hybrid/test-P2")),
    Row(3, "+ structure-aware chunks (rule sections, LARC rows, headers)",
        Cell("phase3_chunking/v2-P3-latency", "phase4_rerank/A0-phase3"),
        Cell("phase3_chunking/test-P3-union", "phase3_chunking/test-P3")),
    Row(4, "+ MiniLM cross-encoder rerank of the top 50 (R1)",
        Cell("phase4_rerank/A1-minilm", "phase4_rerank/A1-minilm"),
        Cell("phase4_rerank/test-P4", "phase4_rerank/test-P4")),
    Row(5, "LangGraph state machine + Langfuse tracing (routing, filters, grader: measured, not adopted)",
        Cell("phase5_routing/S0-parity", None, "same chunks as Phase 4 on 92/92, so answers weren't re-run"),
        Cell(None, None, "test use skipped: retrieval identical to Phase 4")),
    Row(6, "Qdrant in Docker: exact search, server-side RRF, live IDF (C1)",
        Cell("phase6_qdrant/P6-default", None, "top 5 = Phase 4 on 91/92 (one non-gold tie), answers not re-run"),
        Cell(None, None, "measured as Phase 7, the served system")),
    Row(7, "Served by FastAPI (`/ask`, `/search`, `/health`)",
        Cell("phase6_qdrant/P6-default", None, "the API's /search returns this run's top 5 on 92/92 (A0)"),
        Cell("phase6_qdrant/test-P7", "phase6_qdrant/test-P7")),
    Row(8, "LangGraph agent, per-thread memory; single turn = Phase 7 (G0)",
        Cell("production/G0", None, "single turn sends Phase 7's prompt byte for byte on 92/92 (G0), answers not re-run"),
        Cell(None, None, "no test use: the single-turn system is unchanged")),
    Row(9, "v1.3: + cross-edition rulebook dedupe (Jev routing measured, selectable, off)",
        Cell("production/v13-served", None, "top 5 changes on 2 dev questions (n01, n09; C6), answers not re-run"),
        Cell(None, None, "gated on the one-shot blind_v3 set instead (H9, C5); the held-out set wasn't used")),
]


def retrieval_metrics(run: str) -> dict:
    rows = [json.loads(line) for line in open(RESULTS_ROOT / run / "retrieval.jsonl")]
    if not all("first_evidence_rank_single" in r["metrics"] for r in rows):
        raise ValueError(f"{run} was scored before the union-coverage ruler; re-score it first")
    ev = [r for r in rows if r["metrics"]["has_evidence"]]
    lat = [r["latency_s"] for r in rows if "latency_s" in r]
    return {"n": len(rows), "n_ev": len(ev), "hit5": sum(r["metrics"]["evidence_hit@5"] for r in ev) / len(ev),
            "mrr": st.mean(r["metrics"]["rr@10"] for r in ev), "p50_ms": 1000 * st.median(lat) if lat else None}


def answer_metrics(run: str) -> dict:
    run_dir = RESULTS_ROOT / run
    loaded = load_answers(run_dir)
    if loaded is None:
        raise ValueError(f"{run} has no answers graded with the current judge prompt")
    verdicts = {i: dict(v) for i, v in loaded[0].items()}
    hand_file = run_dir / "hand_grades.jsonl"
    hand = [json.loads(line) for line in open(hand_file)] if hand_file.exists() else []
    for g in hand:
        verdicts[g["id"]]["correctness"] = g["correctness"]
    v = list(verdicts.values())
    return {"grounded": st.mean(map(grounded_points, v)), "faithful": sum(x["faithfulness"] == "faithful" for x in v) / len(v),
            "hand": len(hand)}


def cells(c: Cell, with_latency: bool, mark) -> list[str]:
    r = retrieval_metrics(c.retrieval) if c.retrieval else None
    a = answer_metrics(c.answers) if c.answers else None
    out = [f"{r['hit5']:.0%}" if r else "—", f"{r['mrr']:.2f}" if r else "—"]
    note = mark(c.note) if c.note else ""
    if a:
        out += [f"{a['grounded']:.1%}" + ("ʰ" if a["hand"] else ""), f"{a['faithful']:.0%}"]
    else:
        out += ["—" + note, "—"]
    if with_latency:
        out.append(f"{r['p50_ms']:.0f} ms" if r and r["p50_ms"] is not None else "—")
    if not r and note:
        out[0] += note
    return out


def render() -> str:
    footnotes: list[str] = []

    def mark(text: str) -> str:
        if text not in footnotes:
            footnotes.append(text)
        return f"<sup>{footnotes.index(text) + 1}</sup>"

    dev_n = retrieval_metrics(ROWS[0].dev.retrieval)
    test_n = retrieval_metrics(ROWS[0].test.retrieval)
    lines = [
        f"| Phase | System | dev hit@5 | dev MRR | dev Grounded | dev Faithful | p50 retrieval | test hit@5 | test MRR | test Grounded | test Faithful |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in ROWS:
        lines.append("| " + " | ".join([str(row.phase), row.system, *cells(row.dev, True, mark),
                                         *cells(row.test, False, mark)]) + " |")
    lines += ["", f"Dev v2: {dev_n['n']} questions ({dev_n['n_ev']} with retrievable evidence; 60 written blind). "
                  f"Test: {test_n['n']} held-out questions ({test_n['n_ev']} with evidence), used once per phase, "
              "never for choices. hit@5 / MRR@10 use the union-coverage ruler. Grounded = answer points "
              "(correct 1, partial 0.5) only for answers the judge (gpt-4.1) found fully faithful; ʰ = two "
              "approved hand-grade corrections applied. p50 = retrieval latency per question, warm, on one "
              "laptop (Phase 1–3 re-measured 2026-12-04 with identical results). Generated by "
              "`python -m rag_lab.eval.benchmark_table` from `results/`.", ""]
    lines += [f"<sup>{i}</sup> {t}  " for i, t in enumerate(footnotes, 1)]
    return "\n".join(lines).rstrip() + "\n"


def splice(readme: str, table: str) -> str:
    if BEGIN not in readme or END not in readme:
        raise ValueError(f"README.md needs the markers {BEGIN} and {END}")
    return re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), lambda _: f"{BEGIN}\n{table}{END}", readme, flags=re.S)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 if README.md's table is not current")
    ap.add_argument("--print", action="store_true", help="print the table only")
    args = ap.parse_args()
    table = render()
    if args.print:
        print(table)
        return
    current = README.read_text()
    new = splice(current, table)
    if args.check:
        if new != current:
            sys.exit("README.md benchmark table is stale: run `uv run python -m rag_lab.eval.benchmark_table`")
        print("README.md benchmark table is current")
        return
    README.write_text(new)
    print("README.md benchmark table updated")


if __name__ == "__main__":
    main()
