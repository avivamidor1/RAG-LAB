# Lab notes

A table tennis RAG system built as a pre-registered experiment log. Every change is a hypothesis
written before the code, measured against the served system, and adopted only if it passes its rule.

## Executive summary

**Served today (v1.3):** structure-aware chunks → bge-small + BM25 hybrid search in Qdrant
(server-side RRF) → MiniLM cross-encoder rerank, top 50 → 5 → **cross-edition rulebook dedupe**
(new in v1.3) → a LangGraph agent with per-thread memory → gpt-4.1-mini answers with citations.
Jev pre-retrieval routing is wired but off; a request can switch it on.

**Results:** dev v2 hit@5 **87.5%**, MRR **0.698**. Held-out test set: grounded answers **82.1%**
(test use #3, on the Phase 7 system; v1.3 changes the top 5 on only 2 dev questions and wasn't
re-run on the test set). Retrieval p50 ≈ 0.3 s; answer p50 ≈ 3 s; ~$0.0008 per answer.

**Reading the numbers:** hit@5 and MRR@10 are on dev v2 (92 questions, 88 with evidence) unless
marked. Phases 1–3 use the pre-Phase-4 ruler; under Phase 4's union-coverage ruler Phase 3 is
73% / 0.58. Hypotheses are numbered within each phase; H7–H9 continue the Phase 8 series.

| # | phase / experiment | configuration | hit@5 | MRR | latency · cost | verdict, and why | commit |
|---|---|---|---|---|---|---|---|
| 1 | **Phase 1** naive baseline | 510-token windows, bge-small dense, top 5, gpt-4.1-mini | 51% (eval v1: 57%) | 0.38 | ~$0.20 per eval run | **baseline.** Answer score 63% on eval v1. Retrieval causes 9 of 12 failures, so retrieval is fixed first | `043263d` |
| 2 | **Phase 2** hybrid search | BM25 + dense, RRF k=60 | 59% | 0.49 | — | **adopted.** 38 better / 5 worse vs P1 (p<0.001), driven by exact names and codes. Weighted fusion and the codes analyzer were rejected | `043263d` |
| 3 | **Phase 3** structure-aware chunking | rulebook sections, LARC rows, headers (E2a) | 68% (union ruler 73%) | 0.57 (0.58) | 11 ms | **adopted.** 30 better / 16 worse vs P2. Front-page crowding 57 → 14 slots, −19–26% tokens | `043263d` |
| — | Audit + held-out test + dev v2 | 42 blind test questions, 62 blind dev additions | — | — | — | **process fix.** Decisions move to dev v2; the test set confirms once per phase (use #1: Phases 1–3) | `9dd4a41` `ba6ca48` `f1f317b` `ccd7f9e` |
| 4 | **Phase 4** reranking (H1–H9) | MiniLM cross-encoder, top 50 → 5 (R1) | **86%** | **0.69** | p50 273 ms | **adopted.** 27 better / 11 worse (p=0.01). Grounded answers 82 → 88% on dev; test use #2: hit@5 68 → 75%, grounded 74 → 82%. Rejected: bge-base (loses LARC, 1.7 s), bge-m3 (5.8 s, not better), pool of 100 (worse), HyDE, multi-query and decompose (hurt Reddit and LARC) | `d2b100b` `8e63652` |
| 5 | **Phase 5** routing, filters, grader (H1–H6) | LangGraph pipeline, rules-first router, metadata filters, LARC fetch, evidence grader + retry | = R1 | = R1 | graph +0.7 ms | **only the pipeline adopted.** Filters, rewrite, structured fetch and grader each failed to beat R1: a gate that can remove evidence has a cost the reranker can't undo | `da514e7` `7a4f3fd` |
| 6 | **Phase 6** Qdrant backend (H1–H6) | Qdrant exact search, server-side RRF, IDF modifier (C1) | 86.4% (76/88) | 0.695 | e2e p50 291 ms | **adopted on parity.** Top 5 identical except one tie. HNSW and int8 stay off at 80k chunks (no gain) | `0adc3e1` |
| 7 | **Phase 7** FastAPI service (H1–H5) | /search, /ask, /health, concurrency gate, failure drills | = C1 | = C1 | API +1.5 ms; cold start 6.8 s; 3.8 req/s at cap 1 | **shipped.** All 5 hypotheses held. Test use #3: grounded 82.1% (unchanged, as predicted) | `91d388a` (tag `v1.0`) |
| 8 | **Phase 8** agent + memory + Langfuse (H1–H6) | domain refactor, LangGraph agent, contextualize follow-ups, SQLite checkpoints, Langfuse experiments | single turn = C1 | = C1 | follow-up +1.14 s, $0.00015 | **adopted.** Follow-ups hit@5 43 → 79% (+36 points, p=0.12). Parity, memory isolation and the Langfuse match all held | `16c67a7` `ec83e38` (tag `v1.1`) |
| 9 | Phase 8 follow-up: contextualize v2 (**H7**) | entity-preserving rewrite prompt | blind dialogues 67% → 67% | — | $0.018 | **rejected.** No gain on the blind dialogues. v1 already matched the oracle there; the misses are retrieval misses | `0e49f77` |
| 10 | v1.2: Jev pre-retrieval filters (**H8**) | TypeSafe Jev, source + edition filters at P ≥ 0.9 | 78.4% | 0.648 | +209 ms, $0.00004 per query | **rejected.** 11 wrong routes, all at P ≥ 0.93. Reddit and Wikipedia overlap in this corpus, so confidence isn't calibrated | `c960ae8` `80632bd` |
| 11a | v1.3 Step 1: corpus-aware labels + hard source filter (**H9**, dev) | Jev prompt v2, policy v2, dedupe | 85.2% | 0.691 | +~200 ms | **not frozen.** Accuracy 77 → 80 / 92, but 3 confident misroutes are 3 hit@5 losses | `2f356e3` |
| 11b | v1.3 soft routing (C4b replay, free) | RRF boost ×1.10–1.25; rerank boost; edition filter only | 87.5% | 0.704 | — | **edition filter + dedupe chosen.** The RRF boost was inert. The rerank boost was fragile | `11a24fe` |
| 11c | v1.3 Step 2: blind gate (**H9**, blind_v3, 52 q) | Jev edition policy + dedupe vs same-day C1 (82.0% / 0.652) | 82.0% | 0.653 | +201 ms | **formal pass, only under the post-hoc amended rule 4; not served.** One rank of gain; the edition filter fired 2 times of 52 | `cfa5a38` `66e84dd` |
| 12 | **v1.3 final** (served) | C1 + rulebook dedupe "auto", Jev off but selectable | **87.5%** | **0.698** | +0 ms, $0 | **adopted.** Dedupe alone: 2 better / 0 worse on dev and the same gain as Jev-gated dedupe on blind_v3, without the network hop | `b10c8c4` (tag `v1.3`) |

**What the log shows.** The big wins came from retrieval fundamentals: hybrid search (+8 points
hit@5), chunking that follows the documents' structure (+9) and a small cross-encoder (+13 points
for ~260 ms). Every attempt to route or gate before the reranker (LLM routers, metadata filters,
graders, Jev) was measured and rejected or kept off, for the same reason each time: a wrong hard
decision removes evidence the reranker could have found, and at this corpus size the reranker
already captures most of what routing would add. Each "no" was decided by a rule written before
the run, never tuned on the sets that judged it.

---

## How everything was measured

- **Sets.** eval v1 (30 questions, written by the builder) was the ruler in Phases 1–3. **dev v2**
  (92 questions: v1 + 62 written blind) has made every decision since Phase 4. The **held-out test
  set** (42 questions, sha256 `cc67970f341a…`, written by a separate agent) confirms a phase's
  winner once, 3 uses in total, and is never read. **blind_v3** (52 questions) was used once, as
  the H9 gate.
- **Retrieval.** hit@5 = evidence in the top 5; MRR@10 = reciprocal rank of the first evidence
  chunk. From Phase 4 on, a snippet counts at the first rank where the chunks retrieved so far
  cover at least half of it (union coverage). **Off-source** = top-5 chunks whose source type isn't
  a gold source type.
- **Answers.** A gpt-4.1 judge plus deterministic rules, calibrated against hand grades (29/30).
  **Grounded** = answer points (correct 1, partial 0.5) for answers judged fully faithful to the
  retrieved sources. Changed grades were read by hand; approved hand corrections are marked ʰ.
- **Statistics.** Exact sign tests per question ("better / worse" = first-evidence rank). With
  30–92 questions, "no change" usually means "no change we can detect".
- **Rules.** Hypotheses and adoption rules are committed before the run; post-hoc changes are
  labelled and need the user's approval; paid runs need approval first.
- The full raw log (3,200 lines of intermediate tables and command output) is in git:
  `git show d2b4d7b:LAB_NOTES.md`.

---

## Phase 0: Data and setup

**Goal.** One corpus from four sources that differ in shape and authority, with provenance from
day one.

**Changes**
- Resumable downloaders: the ITTF document server (rulebooks), 4 LARC PDFs, PetScan + the
  MediaWiki API (~2,200 Wikipedia articles), the Arctic Shift archive (r/tabletennis).
- `documents.jsonl`: one citable document per line, with URL, edition/year, page offsets and
  infobox metadata.
- `check_gold`: every eval question's evidence must exist verbatim in its sources.

**Metrics**

| source | docs | tokens | median doc |
|---|---|---|---|
| rulebook | 8 | 1.23M | 165k |
| LARC | 4 | 39k | 12.5k |
| Wikipedia | 2,183 | 0.99M | 247 |
| Reddit | 33,650 | 21.5M | 301 |

**Findings**
- **Reddit is 90% of all tokens**, so source imbalance is the defining retrieval problem.
- **The 8 rulebook editions share 60–99% of their text**, which later became v1.3's dedupe.
- **Cleaning can delete facts:** stripping wikitext templates removed country flags (fixed);
  bracket templates are still dropped. LARC tables lose their columns in plain-text extraction.

---

## Phase 1: Naive baseline

**Goal.** An end-to-end RAG with the simplest choices, to see where it fails before fixing anything.

**Changes**
- 510-token windows (64 overlap): 71,222 chunks. bge-small-en-v1.5, exact cosine, top 5.
- gpt-4.1-mini with `[S#]` citations. Eval harness: retrieval metrics, judge, deterministic rules.

**Metrics (eval v1).** hit@5 **57%** (dev v2 later: 51%), MRR **0.38**; answer score 63%
(16 correct, 6 partial, 8 wrong); ~$0.20 per eval run.

**Findings and decision**
- **Retrieval causes 9 of the 12 failures**: with evidence in the top 5, 13 of 16 answers are
  correct. So Phases 2–4 attack retrieval first.
- **Six failure modes**, each assigned to a later phase: exact names lost by dense search,
  cover-page crowding (29 of 150 slots), flattened LARC tables, Reddit drowning the rulebook,
  edition confusion, source misattribution.
- **Judge calibration:** a gpt-4.1-mini judge confused "honest about missing sources" with
  "correct"; gpt-4.1 + code rules agreed with hand grades on 29/30. Use code for every check code
  can do.
- **Adopted as the baseline.**

---

## Phase 2: Hybrid search (BM25 + dense)

**Hypothesis.** BM25 recovers exact names and codes ("Rasanter R47") that dense search misses;
fusion keeps the best of both.

**Changes**
- BM25 as a scipy sparse matrix (144k terms, 7 s build); RRF fusion (k=60, top 50 each).
- Tried and rejected: a "codes" analyzer and weighted min-max fusion.

**Metrics**

| run (eval v1) | hit@5 | MRR | ranks vs P1 |
|---|---|---|---|
| P1 dense | 57% | 0.38 | – |
| BM25 alone | 54% | 0.49 | 11 / 5 |
| **RRF + simple analyzer** | **64%** | **0.53** | **12 / 1 (p=0.003)** |
| weighted 0.3–0.7 | 57–61% | 0.49–0.51 | 11–12 / 2–3 |

Answers 63 → 73% (4 better / 0 worse); $0.23. Dev v2 later: hit@5 51 → 59%, MRR 0.38 → 0.49,
38 better / 5 worse (p<0.001).

**Findings and decision**
- **BM25 is a different retriever, not a worse one**: similar average, different failures.
- **RRF rewards agreement, both ways.** q01 (dense 14, BM25 21) went to rank 2, but q17's BM25
  rank-3 evidence lost to a chunk ranked 20 by both. It stays in the top 50 for a reranker.
- **An analyzer is part of the model**: the "codes" analyzer made "pips-out" a rare term that
  matched Reddit. Weighted fusion had no gain and an unstable best weight.
- **Adopted: RRF + simple analyzer.**

---

## Phase 3: Structure-aware chunking

**Hypothesis.** Chunks that follow each document's structure (rulebook sections, one chunk per
LARC row, a book › chapter › section header) fix cover-page crowding, LARC lookups and editions.

**Changes**
- Per-source chunkers with a header prefix: 80,341 chunks.
- Variants: E1 (windows + headers), **E2a (sections + LARC rows)**, E2b (LARC supplier blocks),
  E3a/E3 (Wikipedia cleanup, Reddit comment chunks).

**Metrics**

| run (eval v1) | hit@5 | MRR | tokens in top 5 | front-page slots |
|---|---|---|---|---|
| E0 = Phase 2 | 64% | 0.53 | 2,028 | 31 |
| E1 headers only | 71% | 0.51 | 2,111 | 23 |
| **E2a** | **79%** | **0.67** | **1,493** | **9** |
| E2b supplier blocks | 75% | 0.61 | 1,657 | 9 |
| E3 + comment chunks | 71% | 0.67 | 1,142 | 9 |

Answers 72 → 82%; $0.19. Dev v2 (union ruler): hit@5 59 → **73%**, MRR 0.49 → 0.58, 32 better /
14 worse (p=0.01); blind LARC 15 → 62%.

**Findings and decision**
- **A header helps only when it says something specific**: window headers name only the book, so
  all eight editions tie.
- **Row-level chunks fit a lookup table**; supplier blocks dilute one product among dozens.
- **E3a/E3 rejected**: less context, but evidence split apart (q28, q21).
- **Adopted: E2a**, with fewer tokens at higher accuracy.

---

## Audit, held-out test set and dev v2 (before Phase 4)

**Question.** Is the 30-question set still a fair ruler?

**Found.** Every variant had been chosen and scored on the same 30 questions; one "correct"
answer (q08) came from model memory; Phase 3's answer gain wasn't significant (4 / 1, p=0.38); a
"hand check" had been copied from the judge and was redone.

**Changes.** The held-out test set (42 questions, committed before any run); grounded score and
sign tests; a closed-book run (42% of dev answered from memory); **dev v2**, with 62 blind
questions, checked against the test set by 8-word evidence shingles.

**Metrics: test-set use #1 (40 with evidence)**

| | P1 | P2 | P3 |
|---|---|---|---|
| hit@5 | 68% | 72% | 68% |
| MRR | 0.60 | 0.57 | 0.58 |
| grounded | 67% | 74% | 74% |
| tokens in top 5 | 2,007 | 2,128 | 1,583 |
| front-page slots | 13 | 17 | 2 |

**Findings and decision**
- **Dev gains didn't transfer as a whole** (dev 57 → 79%, test 68 → 68%): v1 was rich in exactly
  the failures we had designed against. Fewer tokens, no crowding and the answer gains did transfer.
- **From here on:** dev v2 chooses, the test set confirms once per phase, blind subsets are
  reported next to totals.

---

## Phase 4: Reranking and query transformation (H1–H9)

**Hypotheses.** A cross-encoder over the hybrid top 50 raises MRR by ≥ 0.08 and moves ≥ 8 near
misses into the top 5 (H1). Query transforms help rulebooks but hurt exact lookups (H6); HyDE
invents facts on traps (H7). The winner adds +3–6 grounded points (H9).

**Changes**
- **Ruler fix:** multi-row LARC answers can't fit one row-sized chunk, so evidence is counted by
  union coverage. Every phase was re-scored.
- Rerankers: MiniLM-L-6, bge-reranker-base, bge-m3, depth 50 or 100. Transforms: HyDE,
  multi-query, decomposition.

**Metrics (dev v2; R0 = Phase 3)**

| run | hit@5 | MRR | vs R0 | p50 latency |
|---|---|---|---|---|
| R0 Phase 3 | 73% | 0.58 | – | 11 ms |
| **R1 MiniLM, depth 50** | **86%** | **0.69** | **27 / 11 (p=0.01)** | **273 ms** |
| R2 bge-base | 84% | 0.72 | 27 / 8 | 1.7 s |
| R3 bge-m3 | 89% | 0.75 | 32 / 8 | 5.8 s |
| R4 MiniLM, depth 100 | 83% | 0.69 | 1 / 8 vs R1 | 515 ms |
| HyDE / multi-query / decompose | 70 / 74 / 72% | 0.56–0.57 | 20/23 · 15/19 · 7/12 | 1.0–1.7 s |

Answers R0 → R1: grounded 81.5 → **87.0%**ʰ (11 / 5, p=0.21); $1.23. **Test use #2:** hit@5
68 → 75%, MRR 0.58 → 0.60, grounded 74 → **82%** (6 / 3); $0.31.

**Findings and decision**
- **A small cross-encoder is the lab's biggest single gain**: +13 points hit@5 for ~260 ms. It
  reads question, header and body together, which rulebook paraphrases need (rulebook 62 → 92%).
- **Bigger isn't reliably better**: bge-m3 vs MiniLM is 16 / 15 head to head at 20× latency;
  bge-base loses LARC; a deeper pool promotes more near-duplicates.
- **Transforms cancel out**: +21–26 points on rulebooks, losses on Reddit and LARC. HyDE searched
  for its own inventions ("37 degrees", "1,000 CHF fee").
- H1, H5, H6, H7, H9 held; H3 and H8 were refuted (reranking fixed q11, q12, n17, n23).
- **Adopted: R1** (p<0.05, blind subset agrees, no source loses > 1 question, p50 < 1 s).

---

## Phase 5: Routing, metadata filters and observability (H1–H6)

**Hypotheses.** An LLM router labels the source type of ≥ 85% of questions (H1); source/edition
filters remove noise and wrong routes cost little (H2); a rulebook rewrite (H3), a LARC supplier
fetch (H4) and an evidence grader with one retry (H5) each add to R1.

**Changes**
- A LangGraph state-machine pipeline, a `SearchBackend` interface and Langfuse tracing hooks.
- A rules-first router (cues, then gpt-4.1-mini); hard and union filters; rewrite, fetch and
  grader nodes.

**Metrics (dev v2, against R1)**

| experiment | result |
|---|---|
| S1 router accuracy | rules alone 33/92 (33/34 precise); rules → LLM **79/92**, p50 718 ms |
| S2 oracle routing + hard filter (ceiling) | hit@5 86%, MRR 0.72, 8 / 2 (p=0.11) |
| S2 real router + hard filter | hit@5 **78%**, MRR 0.64, 9 / 11; Reddit −6 |
| S2 real router + union | 86%, 0.69, 0 / 4 |
| S3 rulebook rewrite | 1 / 2, +1.6 s |
| S4 LARC fetch | fired once, nothing changed |
| S5 grader + retry | grounded 87.0 → **84.8%**, 2 / 4; 31 retries; +$0.095 per run |

**Findings and decision**
- **A wrong hard filter costs more than a right one gains**: a misroute removes the whole correct
  source; a right route removes noise the reranker already ignored. Even oracle routing is worth
  ~+0.03 MRR, not significant.
- **The grader created a false abstention** (n02): measure every gate's false positives first.
- **Adopted:** pipeline, backend interface, tracing (parity with R1, +0.7 ms). **Not adopted:**
  filters, rewrite, fetch, grader. No test use, since the system didn't change.

---

## Phase 6: Production search backend, Qdrant (H1–H6)

**Hypotheses.** Qdrant reproduces R1 (≥ 91/92 identical top 20); HNSW at ef=128 keeps recall
≥ 0.99; server-side RRF is ≥ 30% faster; int8 saves memory; live IDF matches baked BM25 weights.

**Changes**
- Qdrant in Docker (dense 384-d + BM25 sparse), server-side RRF (k+1 for 0-based ranks), the IDF
  modifier (new documents searchable without re-indexing), payload indexes on source and edition.
  NumPy stays as the fallback.

**Metrics (dev v2)**

| run | top 5 vs R1 | hit@5 / MRR | first stage p50 | end-to-end p50 |
|---|---|---|---|---|
| Qdrant exact, client RRF | 92/92 (top 20 84/92) | 86% / 0.69 | 21 ms | 291 ms |
| HNSW ef=128 | 2 changed | 86% / 0.69 | dense 2.2 ms | — |
| **C1: server RRF + IDF modifier, exact** | 1 changed (q07, a tie) | **86.4% / 0.695** | 18 ms | **277–291 ms** |

HNSW recall@50 was 0.955, not ≥ 0.99. Server RRF −26% latency. int8 is 4.1× smaller but saves
nothing while the originals stay in RAM.

**Findings and decision**
- **"Identical results" is a stronger claim than "same quality"**: BM25 near-ties (|Δ| ≤ 1e-5)
  between editions reorder the rank-50 candidate with identical metrics. The parity rule was
  amended post-hoc, with approval.
- **Edition-repeated content makes HNSW recall poor**, and exact search is ~4 ms at 80k chunks.
- **Adopted: C1** (exact, server RRF, live IDF); HNSW and int8 off. No test use (1 top-5 change).

---

## Phase 7: Production API (H1–H5)

**Hypotheses.** `/search` equals the eval's top 5 on 92/92; the API adds ≤ 5 ms; warm-up removes
the cold-start penalty; throughput plateaus at 3–5 req/s; Qdrant failures return 503s and recover
without a restart; test grounded stays at 82% ± 7.

**Changes**
- FastAPI `/ask`, `/search`, `/health`; a concurrency gate with queue and request timeouts.
- Optional API key, structured logs, startup warm-up; a generated README benchmark table enforced
  by a test.

**Metrics**

| check | result |
|---|---|
| A0 parity | 92/92 top 5 |
| A1 latency | API +1.5 ms; cold start 6.8 s; first request 303 ms warm vs 4,029 ms cold; p50 291 ms |
| A2 concurrency | 3.7–3.9 req/s at any cap → `MAX_CONCURRENCY=1` |
| A3 failure drills | Qdrant down → 503 in 25–51 ms, recovers in 1.8 s; no key → 503; timeout → 504 |
| A4 `/ask` smoke | 5/5, every citation resolves, p50 3.0 s, $0.0036 |
| T1 test use #3 | hit@5 75%, MRR 0.60, grounded **82.1%** (= Phase 4), faithful 98%; $0.31 |

**Findings and decision**
- All five hypotheses held. One run already uses every CPU core, so concurrency only time-slices;
  a cap of 1 plus fast 503s bounds latency under overload.
- **Shipped and tagged `v1.0`.**

---

## Phase 8: Agent, memory and Langfuse experiments (H1–H6)

**Hypotheses.** A domain refactor is behaviour-neutral (H1); a LangGraph agent's single turn
equals C1 byte for byte (H2); rewriting follow-ups recovers most of the oracle's hit@5 (H3) for
one cheap call (H4); threads never leak and survive restarts (H5); Langfuse experiments match
`results/` (H6).

**Changes**
- Domain layout (`core/`, `ingestion/`, `retrieval/`, `agent/`, `api/`, `eval/`); frozen phase
  code in `experiments/`, which production code may not import (enforced by a test).
- LangGraph agent: `contextualize` (follow-ups only) → `retrieve` → `generate`; ids-only state,
  SQLite per-thread memory, prompts that render Phase 7's byte for byte, typed citations.
- API: `thread_id`, `/threads/{id}`, `search_query`, `rewritten`. Langfuse datasets and
  experiments (localhost only; refuses the held-out set).

**Metrics**

| check | result |
|---|---|
| R0 refactor parity | P3 and R1 92/92; C1 90/92 top 5 (verified BM25 rank-50 ties; accepted post-hoc) |
| G0 single turn | top 5 92/92, prompts byte-identical 92/92, 0 LLM calls before retrieval, +0.48 ms |
| M1 follow-ups (14 dependent) | hit@5 **43% → 79%** (oracle 100%); MRR 0.20 → 0.73; 6 / 1 (p=0.12) |
| M1 topic switches (4) | 75% → 75%, top 5 changed on 1 |
| rewrite cost | p50 1.14 s, $0.00015 |
| M3 memory | 3.3 KB per turn, isolated, survives a restart |
| L1/L2 Langfuse | server aggregates = `results/` to 6 decimals; +2.0 ms per item |

**Findings and decision**
- **Contextualizing works; its misses are named entities** (it dropped "Tuttle" and "Harmeet
  Desai", and "corrected" *Moregard* into a spelling BM25 no longer matches).
- **Adopted:** the agent replaces the Phase 7 pipeline, with contextualize v1; a web UI with a
  Pipeline Inspector followed. Spend $0.12. **Tagged `v1.1`.**

---

## H7: Contextualize prompt v2 (entity-preserving)

**Hypothesis.** A rewrite prompt that keeps entity names verbatim raises dependent hit@5 by ≥ 10
points on a new blind dialogue set (d19–d30, committed first), with no loss on topic switches.

**Changes.** `CONTEXTUALIZE_SYSTEM_V2`, selectable with `contextualize_prompt="v2"`.

**Metrics ($0.018)**

| set | dependent hit@5 v1 → v2 | oracle |
|---|---|---|
| blind d19–d30 (decides) | 67% → 67% (0 / 0) | 67% |
| d01–d18 (in-sample) | 79% → 86% (d06 fixed) | 100% |

**Findings and decision.** No room to win: on the blind set v1 already equals the oracle, so every
miss is a retrieval miss. **H7 failed**; v1 stays the default, v2 stays in the code, off.

---

## H8 (v1.2): Pre-retrieval filters routed by TypeSafe Jev

**Hypothesis.** A hosted decision model (TypeSafe Jev, per-label probabilities) routing source and
edition filters at P ≥ 0.9 beats C1 on hit@5 (≥ 86.36%), MRR (≥ 0.7146, C1 + 0.02) and
off-source chunks.

**Changes**
- `agent/routing.py`: `JevClient`, a cached `JevRouter`, policy v1; a `route_filters` node before
  `retrieve` (filters both Qdrant sub-searches); the route shown in `/ask` and the Inspector.

**Metrics (dev v2, $0.0039, Jev p50 209 ms)**

| run | hit@5 | MRR | off-source / q | ranks vs C1 |
|---|---|---|---|---|
| C1 | 86.36% | 0.6946 | 0.41 | – |
| Jev ≥ 0.9 | **78.41%** | **0.6477** | 0.55 | 6 / 8; hit@5 lost on 8 |
| replay: edition filter only (post-hoc) | 86.36% | 0.6999 | 0.37 | 3 / 0 |
| replay: guard / union (post-hoc) | 85.23% | 0.6954 / 0.6890 | 0.28 / 0.40 | 2 / 1 · 0 / 3 |

**Findings and decision**
- **The threshold didn't protect**: all 11 wrong routes had P(source) 0.93–1.00, the same
  confusions as Phase 5 (Reddit "community facts" → Wikipedia; event formats → rulebook). Jev
  judges what *kind* of text answers, not which source in *this* corpus holds it.
- Even perfect precision wouldn't pass (MRR 0.7068). Edition labels were 24/24 correct.
- **A rulebook filter with no edition fills the pool with eight copies of one law** (n14: rank
  2 → 6), which led to the v1.3 dedupe.
- **H8 failed.** `route="jev"` stays an off toggle.

---

## H9 (v1.3): Corpus-aware Jev labels, edition filters and rulebook dedupe

**Hypothesis (amended before any code, with the user).** Jev labels rewritten for this corpus
(rulebook = strictly ITTF laws; Reddit = match details, recent results, equipment; Wikipedia =
biographies, history, formats). Policy v2: a confident edition filters source + edition, else a
confident source filters source. **Dedupe** collapses rulebook chunks from different editions with
the same section header and word Jaccard ≥ 0.7. **Gate** on a fresh blind set vs same-day C1, all
five must hold: (1) zero hit@5 regressions; (2) worse ≤ better; (3) MRR ≥ C1; (4) off-source ≤ C1;
(5) MRR > C1 or off-source < C1.

**Changes**
- `ROUTE_PROMPT` v2 labels (plus `multiple` / `none` editions), `decide_v2`, and later policy
  **`edition`** (source label advisory only); `route_policy` config.
- `retrieval/dedupe.py`; `Retriever.search(dedupe=…)` ranks the whole pool, dedupes, cuts to k.
- Single-use gate script `c5_h9_gate.py` (refuses the test set, a wrong sha256, a second run).

**Metrics**

| step | variant | hit@5 | MRR | off-source | ranks vs C1 |
|---|---|---|---|---|---|
| C4, dev ($0.0042) | C1 | 86.36% | 0.6946 | 0.41 | – |
| | v1.3 hard filter + dedupe | 85.23% | 0.6905 | 0.26 | 7 / 4; lost q23, n04, n16 |
| | C1 + dedupe | 87.50% | 0.6984 | 0.50 | 2 / 0 |
| C4b replay (free, post-hoc) | **edition filter + dedupe** | 87.50% | **0.7037** | 0.47 | **5 / 0** |
| | RRF boost ×1.10 (×1.15–1.25) | 87.50% | 0.7037 (0.7018) | 0.46 | 5 / 0 (5 / 1) |
| | rerank boost ×1.10 (×1.25) | 87.50% (85.23%) | 0.7032 (0.6943) | 0.40 | 6 / 2 (6 / 3) |
| C5, blind_v3 52 q ($0.0024, Jev p50 201 ms) | C1 | 82.00% | 0.6522 | 0.56 | – |
| | **v1.3 (gated)** | 82.00% | 0.6531 | 0.60 | 1 / 1 |
| | C1 + dedupe | 82.00% | 0.6531 | 0.63 | 1 / 0 |
| | v2 hard source filter | 84.00% | 0.6936 | 0.12 | 4 / 1 |

**Findings**
- **Step 1:** Jev source accuracy 77 → **80/92** (7 of 11 wrong routes fixed), but the 3 remaining
  confident misroutes (P 0.91–0.99) are exactly the 3 hit@5 losses; n04 was caused by the label
  text itself. Partly in-sample, since the labels were written from C3's failures.
- **C4b:** the RRF boost was inert; the rerank boost was fragile. **Locked: policy `edition` +
  dedupe**, with gate rule 4 amended post-hoc and labelled (off-source ≤ C1 + dedupe, since dedupe
  swaps duplicate copies for chunks often from other sources). Both verdicts reported.
- **C5:** formal **PASS** only under the amended rule 4 (original: 0.60 > 0.56, fail). The edition
  filter fired on 2 of 52 questions and changed neither.

**Decision (with the user): served = C1 + dedupe; Jev off but selectable.**
- v1.3 matched C1 + dedupe on the blind set; the ~200 ms TypeSafe call, which sends every question
  to a third party, bought one rank.
- **Dedupe "auto"** runs without Jev on every query unless it names an edition, year or version
  change. C6 on dev: hit@5 86.36 → **87.50%**, MRR 0.6946 → **0.6984**, 2 / 0; no added latency
  (the reranker already scores the whole pool); served retrieval p50 297 ms.
- **Jev stays wired:** `"route": "jev"` per request in `/search` and `/ask`, a web UI toggle,
  `400 route_unavailable` when no router is configured.
- **Lesson:** a formal pass under an amended rule is no reason to keep a network hop on the hot
  path. v1.3's durable win is the dedupe. **Tagged `v1.3`.**

---

## Open leads (each needs its own pre-registration and a new blind set)

- **Hard source filtering** did best on blind_v3 (MRR 0.6936 vs 0.6522) but lost 3 dev questions
  to confident misroutes; a calibrated or abstaining router might keep the gain.
- **A deterministic first-stage tie-break** (score, then chunk id): Qdrant RRF ties make replays
  differ from live searches at the rank-50 cut.
- **Multi-row LARC answers** (n20, n25): the miss is reranking and supplier size, not recall.
- **Parent/child retrieval for Reddit comments**: small chunks to match, neighbours to read.
