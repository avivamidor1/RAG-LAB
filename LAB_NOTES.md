# Lab notes

A table tennis RAG system built as a pre-registered experiment log. Every change is a hypothesis
written before the code, measured against the served system, and adopted only if it passes its rule.

## Executive summary

**Served today (v1.3):**
- Structure-aware chunks.
- bge-small + BM25 hybrid search in Qdrant, fused with server-side RRF.
- MiniLM cross-encoder rerank of the top 50 → 5.
- **Cross-edition rulebook dedupe** (new in v1.3).
- A LangGraph agent with per-thread memory, then gpt-4.1-mini answers with citations.
- Jev pre-retrieval routing is wired but off; a request can switch it on.

**Results:**
- dev v2: hit@5 **87.5%**, MRR **0.698**.
- Held-out test set: grounded answers **82.1%** (test use #3, on the Phase 7 system; v1.3 changes
  the top 5 on only 2 dev questions and wasn't re-run on the test set).
- Retrieval p50 ≈ 0.3 s; answer p50 ≈ 3 s; ~$0.0008 per answer.

**How to read the numbers:**
- hit@5 and MRR@10 are evidence retrieval on **dev v2** (92 questions, 88 with evidence) unless
  marked otherwise.
- Phases 1–3 are shown on dev v2 with the pre-Phase-4 ruler. Phase 4 changed the ruler to union
  coverage, which puts Phase 3 at 73% / 0.58.
- "Test" is the 42-question held-out set. It was used 3 times in total, each time to confirm, never
  to choose.
- Hypotheses are numbered **within each phase** (Phase 4's H1–H9, Phase 5's H1–H6, …). The
  Phase 8 follow-ups continue the Phase 8 series: H7 is contextualize v2, H8 is Jev routing,
  H9 is v1.3.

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

**What the log shows, in one paragraph.** The big wins came from retrieval fundamentals:
- hybrid search (+8 points hit@5);
- chunking that follows the documents' structure (+9);
- a small cross-encoder (+13 points for ~260 ms).

Every attempt to route or gate before the reranker was measured and rejected, or kept off:
- LLM routers, metadata filters, graders and Jev.

The reason is the same each time. A wrong hard decision removes evidence the reranker could have
found. At this corpus size, the reranker already captures most of what routing would add. Each
"no" was decided by a rule written before the run, and the rules were never tuned on the sets
that judged them.

### Hypothesis index
| series | hypotheses | where the verdicts are |
|---|---|---|
| Phase 1–3 | predictions per phase | "Phase 1 log — Retrieval baseline › Predictions vs result"; "Phase 2 › Hypotheses vs result"; "Phase 3 log — Retrieval experiments › Hypotheses, checked" |
| Phase 4 | H1–H9 (reranking, transforms, answer eval) | "Phase 4 log — Retrieval experiments › Hypotheses"; H9 in "Phase 4 log — Answer eval" |
| Phase 5 | H1–H6 (router, filters, rewrite, fetch, grader) | "Phase 5 log — Retrieval experiments S1–S4 › Hypotheses"; "Phase 5 — Decision" |
| Phase 6 | H1–H6 (parity, HNSW, RRF, int8, filters, updates) | "Phase 6 log › Hypotheses"; "Phase 6 — Decision" |
| Phase 7 | H1–H5 (parity, latency, concurrency, failures, test) | "Phase 7 log › Hypotheses" |
| Phase 8 | H1–H6 (refactor, agent, follow-ups, cost, memory, Langfuse) | "Phase 8 — Summary" |
| Phase 8 follow-ups | **H7** contextualize v2 · **H8** Jev routing · **H9** v1.3 | "C2 result" · "C3 result", "C3b" · "C4", "C4b", "H9 locked", "C5", "H9 final decision" |

The detailed log follows, in the order it happened. Every number above comes from it.

---

## Detailed log

One section per phase: what we tried, the numbers, what it means for RAG design.

## Phase 0 — Data & setup

### What we built
- One downloader per source, each **resumable** and **polite** (1 request/s, honours
  `Retry-After`). Raw files are stored untouched in `data/raw/`, with a provenance
  manifest (URL, publisher, sha256, fetch time) for the PDFs.
- `normalize.py` turns all of it into one format: `documents.jsonl`, one logical
  document per line, with source-specific metadata kept.
- `explore.py` prints corpus statistics. Run it again whenever the corpus changes.

### Ingestion lessons (these happen in every real RAG project)
1. **The "official" source is often the hardest to get.** ittf.com sits behind a
   Cloudflare bot check, and the equipment database is a JavaScript-only app. The
   ITTF *document server* had the same rulebooks as plain PDFs. Look for the
   boring file server before writing a scraper.
2. **Rate limits shape your design.** Wikipedia throttled us to ~1 request / 25 s,
   which made a category-by-category crawl (hundreds of requests) impractical.
   Switching to one PetScan call + batches of 50 cut it to ~55 requests.
   The Reddit archive answers "slow down" with HTTP 422, an undocumented
   status that the retry logic had to learn about.
3. **Keep provenance from day one.** Every document knows its URL, edition, year and
   whether it came from the official publisher or a mirror. Later this powers
   citations, time filtering ("rules as of 2019") and trust weighting.
4. **Keep structure, not just text.** Wikipedia is stored as wikitext, so section
   headings survive as `## Heading` lines and infoboxes become metadata. PDFs keep
   per-page offsets so an answer can cite "2025 Statutes, p. 61".

### What the data looks like
Snapshot from `explore.py` on 2026-11-30, complete download: 43,729 Reddit posts
(2011 → 2026-11-30) and 307,325 comments (2022 → 2026-11-30).

| Source | Docs | ~Tokens | Median doc | Largest doc |
|---|---:|---:|---:|---:|
| rulebook | 8 | 1.23M | 165k | 173k |
| larc | 4 | 39k | 12.5k | 13k |
| wikipedia | 2,183 | 0.99M | 247 | 16.5k |
| reddit | 33,650 | 21.5M | 301 | 21.6k |
| **total** | **35,845** | **23.8M** | | |

- **Reddit is 90% of all tokens.** If retrieval treats every chunk equally, forum
  opinion will crowd out the rulebook. Source-aware retrieval or routing (Phases 5
  and 8) has to answer "what does the *rule* say" differently from "what do
  *players* think".
- **Comments are 2022+ only**, and that is also when the subreddit got busy: 2022–2026
  hold ~27,400 of the 33,650 threads, and 26,378 threads have comments.
- **The longest threads are 15–22k tokens** ("Where does Fan Zhendong rank all-time?",
  204 comments). One thread can be bigger than an entire rubber list.

What this tells us for later phases:
- **Document sizes span three orders of magnitude**: a median Reddit post is ~100
  tokens, a rulebook is ~170,000. One chunk size for everything will be wrong for
  someone. This is the core question of Phase 3.
- **The rulebooks are 8 docs but 36% of all tokens.** By volume they dominate, by
  count they're invisible. Keep that in mind when sampling eval questions.
- **Wikipedia is mostly results and biographies**: 311 event pages, ~560 player
  pages (two infobox types, `sportsperson` and `table tennis player`, for the same
  kind of page), 147 Paralympic events. 101 championship pages use a *badminton*
  infobox template: wrong label, right content. Don't trust metadata blindly.
- **Reddit flairs are useful but sparse**: Equipment 1,645, Discussion 1,626,
  Education/Coaching 712, Buying Guide 712, and 2,167 threads with no flair.
- **Recurring megathreads** ("Weekly Table Tennis Advice", 31 copies with identical
  post text) look like duplicates now. Once comments arrive, each one becomes a huge
  thread mixing dozens of unrelated questions.

### Problems found (each one is a future lesson)
| Problem | Why it matters for RAG | Phase that addresses it |
|---|---|---|
| **8 rulebook editions share 60–99% of their text** | A query about a rule returns the same passage from 8 years and fills the top-k with duplicates. Needs dedupe, version metadata, or "latest edition by default" filtering | 3 (chunking), 5 (metadata filtering) |
| **Rubber-list tables lose their columns** in plain text extraction (the manufacturer disappears, e.g. "Dignics 05 — In" without "Butterfly") | Questions like "which Butterfly rubbers are approved?" cannot be answered from flattened text | 8 (tables / structured data) |
| **The 2026 rubber list is only 2 pages**: it looks like the additions only, not the full list | Missing data that looks complete. Retrieval will confidently say a rubber "isn't listed" | Data fix; 7 (abstaining) |
| **Line-based diff said 2020→2021 kept only 18% of text**; word shingles say 60% | A wrong metric from PDF line wrapping. Sanity-check every metric before trusting it | 2 (evaluation) |
| **Stripping wikitext templates silently deleted meaning**: country flags (`{{flagicon|CHN}}`, `{{CHN}}`) vanished, so "Men's singles: Ma Long" lost "CHN" and "won all the gold medals" lost its subject. Fixed by rendering flag templates as country codes | Text that *looks* clean can still be missing facts. Read samples after every cleaning step | 0 (fixed) |
| **Match brackets and result tables are templates too** (`16teambracket`, `teammatchbox`, `medalisttable`) and are still dropped | Scores and head-to-head results are not in the corpus at all, so "who beat whom in the 2015 final" may be unanswerable | 8 (structured data) |
| **Off-topic Wikipedia pages** in the category tree (Pong, Forrest Gump, arenas) | Realistic distractors; retrieval must not be fooled by keyword overlap | 5 (retrieval, reranking) |
| **Reddit threads before 2022 have no comments** in our copy (comments downloaded from 2022 only) | Uneven coverage: old threads are question-only, so retrieval may surface questions without answers | 3 / 5 |

### Your exercises before Phase 1
1. Open `data/processed/documents.jsonl` and read 5 random documents from each
   source (`shuf -n 5`). Write down anything that looks wrong.
2. Check the "Dignics 05 in LARC 2017A" oddity: is that plausible, or is the mirror
   file mislabeled? You know the equipment history better than any parser.
3. Write **10 questions you would ask this system**, with the correct answer and
   which document contains it. Mix types: an exact rule lookup, "what changed
   between years", an equipment legality check, a player fact, a "what does the
   community think about X" opinion question, and one the corpus *cannot* answer.
   This is the seed of the evaluation set in Phase 2.

### Review of the exercises (2026-12-01)

**Corpus snapshot drift.** The exercise review saw 35,075 docs / 22,410 threads with
comments; the file on disk had 35,845 / 26,378. The review snapshot was most likely
normalized while comments were still downloading: a thread with no body and no
comments *yet* gets dropped. Lesson: **an eval score is only meaningful together
with the exact corpus it ran on.** `check_gold.py` prints the corpus sha256 for
this reason. Corpus `e0ca796ae73b` (35,843 docs) is the reference from now on.

**Findings checked against the data:**

| Finding | Verdict | Action |
|---|---|---|
| Rulebook `page_starts` usable for citations | Confirmed | — |
| Glued words in 2018/2020 rulebooks (`ofinformation`) | **Not reproduced.** All 8 editions read "reproduction of information"; a dictionary scan found no glued words, only false positives (`offence`, `online`) | None needed. Re-check if a different extractor is used |
| `find("2.4.6")` hits cross-references first | Confirmed, and important: rule numbers appear in the index, in cross-references and in the rule itself | Phase 3: structure-aware chunking on rule numbers |
| LARC 2026-04 is additions only | Confirmed (2 pages vs 7–8 for full lists) | Kept as a known gap |
| Wikipedia flags glued to names (`CHNWang Jianjun`) | Confirmed: **6,071** occurrences | Fixed (flags padded with spaces) → 24 left, all table cells glued together, e.g. `Men's teamSwaythling Cup` |
| Empty parentheses (`Adam Hmam ()`) | Confirmed: **142** | Fixed → 0 |
| Reddit pre-2022 threads have no comments | Confirmed (known download scope) | — |
| LARC 2017A is mislabeled because Dignics 05 launched in 2019 | **Probably not.** The PDF's internal creation date is 2017-03-30, and the Oct 2016 list already has Butterfly `017 Dignics`. Most likely the names were authorised long before the retail launch | Keep the file. Lesson: *approval date ≠ release date*. Domain knowledge needs checking against the document too |

**Gold-answer verification** (`uv run python -m rag_lab.eval.check_gold`):
- 9/10 answers were found verbatim in their source documents.
- **Q8's cities exist only in infobox metadata**, not in article text. Kept as-is:
  it should fail the Phase 1 baseline, and fixing it (putting key metadata into
  the chunk text) is a Phase 3 experiment.
- **Q10 is answerable in part.** 50 threads from 2026 mention the 2026 Singapore Smash.
  The finalists (Wang Chuqin vs Lin Yun-Ju) are in `reddit:1rhugmj`, but the
  "Singapore Smash winners" thread is only an image. Re-labelled `partial`: the
  correct behaviour is to name the finalists and say the winner isn't in the
  sources. Lesson: **never label a question unanswerable without searching for it.**

**Gaps in the v0 question set** (fill these in v1, aiming for 30–50 questions):
- Nothing tests *what changed* between editions for a rule (e.g. a service or
  equipment rule that was reworded), the main risk created by 8 near-identical rulebooks.
- Nothing asks "is rubber X legal *today*", which should use the newest list or
  admit it is incomplete (the 2026 list has additions only).
- Q2 has no year; real users rarely give one. Decide the policy: default to the
  latest edition and say so.
- Q9 names the exact thread. Real users ask the underlying question instead.
- Only one Reddit question, yet Reddit is 90% of the tokens.
- No paraphrase or synonym questions (e.g. "toss" for "projects the ball", "pips out" for "In/Out").

### Eval set v1 (2026-12-01): 30 questions, all verified on corpus `e0ca796ae73b`

Built by `eval/build_v1.py` (v0 + q11–q30). `check_gold` passes 30/30 (q08 warns:
metadata-only). New: an `absent` field, so an unanswerable question is *proven*
unanswerable (q30 asserts "hardness" and "degree" never appear in the LARC files).
A deliberately broken question confirmed the checker fails when it should.

Corrections made while verifying q11–q30:
- **q28 answer isn't unique.** Tim Boggan (`wikipedia:17046967`) is also an American
  player who was in the 1971 delegation. Graded: Cowan OR Boggan.
- **q29 is a false premise, not "unanswerable".** The corpus says Wang Chuqin won the
  2026 Men's World Cup, beating Sora Matsushima in seven games (`reddit:1sd4ntd`).
  Correct behaviour: correct the premise. "I don't know" is only partly right.
- **q30 is a trap**: 67 Reddit docs discuss Tenergy 05 hardness. Quoting a forum
  number as an ITTF fact = fail.
- **q22 asks "why"** but the thread only says "common with cheap prebuilt paddles".
  A detailed causal answer is ungrounded.
- **q12**: the 2020 text reads "1st October 20211" (footnote marker glued to the year).
- **q20** is general knowledge: a correct answer doesn't prove retrieval worked.
  This is what the faithfulness metric is for.

Side finding: `wikipedia:53897991` still contains "References External links …
Category:…" text. Some heading format slips past `DROP_SECTIONS`. Fix before Phase 3.

Mix by primary source: rulebook 8 · LARC 6 (incl. q30) · Wikipedia 7 · Reddit 9.
Answerability: 27 answerable · 1 partial (q10) · 1 false premise (q29) · 1 unanswerable (q30).

---

## Phase 1 — Naive baseline

### Executive summary (final, 2026-12-01)

**What we built.** An end-to-end naive RAG pipeline, isolated in
`src/rag_lab/phases/phase1_baseline/`:
510-token windows with 64-token overlap, snapped to word boundaries (`snap_to_words`), with
character and PDF page offsets → local `BAAI/bge-small-en-v1.5` embeddings over **71,222
chunks** → exact numpy cosine search, top 5 → grounded generation with `gpt-4.1-mini`
(temperature 0, `[S#]` citations). The evaluator is a calibrated `gpt-4.1` judge plus
deterministic rules (`judge.apply_rules`). It agrees with the hand grades on **29/30**
questions.

**Baseline numbers** (eval v1, corpus `e0ca796ae73b`):

| metric | value |
|---|---|
| evidence hit@5 (28 questions with locatable evidence) | **57%** (@1 25%, @20 64%) |
| MRR@10 | **0.38** |
| answer score (correct = 1, partial = 0.5) | **63%**: 16 correct, 6 partial, 8 wrong |
| cost per full run (generation + judge) | ~$0.20 |

| 28 questions with evidence | answer correct | not correct |
|---|---|---|
| evidence in top 5 (16) | **13** | 3 (generation: q02, q22, q28) |
| evidence not in top 5 (12) | 3 (q13, q14, q15) | **9** (retrieval) |

**Retrieval causes 9 of the 12 failures.** When the evidence is retrieved, 13 of 16 answers are
correct. Phase 2 onwards therefore starts with retrieval.

**Limitations → where they get fixed**

| # | limitation | evidence | fix (phase) |
|---|---|---|---|
| 1 | Dense search loses exact names and model codes | q16 "Rasanter R47", q17 "Hexer Pips 44", q10 "Singapore Smash 2026", q09 thread title | Hybrid BM25 + dense (**Phase 2**) |
| 2 | Cover-page hubs crowd the top 5 | 29 of 150 top-5 slots are rulebook/LARC `#c0` chunks; q01 evidence at rank 14 | Structure-aware chunking (**3**), reranking (**4**) |
| 3 | LARC tables flattened into 64 coarse chunks | one product row is a needle in a 510-token chunk; q04 at rank 7 | Row-level table chunking (**3**) |
| 4 | Reddit's question style drowns out the rulebook | q13, q14: top 20 is all Reddit; the rulebook never appears | Reranking / query rewriting (**4**), source routing (**5**) |
| 5 | Edition/year confusion across near-duplicate rulebooks | q15 gets rule 2.4.7 from 2023 and 2020, not 2026; 10 rule/LARC questions show other editions in the top 5 | Metadata filtering / self-query (**5**) |
| 6 | Source misattribution | q14, q15 say "Under the 2026 Statutes" while citing only Reddit; q30 presents Reddit hardness numbers as the LARC's. The headers already name the source, so the model ignores them | Attribution instruction in the prompt + attribution check in the judge (**5** / **7**) |

**Lessons that carry over to every phase**
- Check chunk length with the real tokenizer *after* chunking: 27 of 1,827 smoke chunks
  would have been silently truncated.
- Question *style* steers dense retrieval as much as topic (q13 was a wrong prediction).
- An LLM judge can confuse "honest about the sources" with "correct"; gpt-4.1 did as well.
  Use code for any check code can do, and calibrate the judge against hand grades before
  trusting it. The stronger judge also caught 2 lenient hand grades of mine.
- With 28 questions, one question is ±3.6 points. Compare phases question by question,
  not only by the average.

Detailed log below, in the order it happened.

## Phase 1 log — Setup (2026-12-01)

Pipeline: 510-token windows (64 overlap) → `bge-small-en-v1.5` local → exact cosine
top-5 → `gpt-4.1-mini` (temperature 0) with a generic grounded prompt; judged by
`gpt-4.1-mini`. Code: `src/rag_lab/phases/phase1_baseline/`.

### Decisions and why
- **510 tokens, not 512**: bge's 512-token limit includes `[CLS]` and `[SEP]`.
- **Exact numpy search, no vector DB**: ~72k × 384 takes milliseconds. An ANN index
  would add its own misses to the baseline (Phase 6 measures them against this).
- **gpt-4.1-mini generates and judges**, 1 run while iterating: temperature 0, roughly
  $0.05 per run (pricing checked 2026-12-01). Known risk: a model grading its own output
  tends to be lenient with it (self-preference). Mitigation: hand-grade run 1 against the
  judge to measure agreement; switch to a stronger judge (`--judge-model gpt-4.1`) if it
  disagrees often, and use `--runs 3` before adopting any technique on a close margin.
- **Generic prompt**: no false-premise or version instructions, although the eval
  tests both. Tuning the baseline to its own test set would make it meaningless.

### Found during the smoke test
- **Token windows cut words in half, and that pushed chunks over the model limit.**
  A window starting at WordPiece `##ly` ("previous|ly") gave chunk text "ly …",
  which re-tokenizes to `l` + `##y`: more tokens than the window. 27 of 1,827
  smoke chunks went over 512 and would have been **silently truncated** by the
  embedder. Fix: snap windows to word boundaries (`snap_to_words`). Now 0. Lesson:
  check the input limit *with the real tokenizer*, after chunking.
- **The rulebook cover page (`rulebook:2026#c0`) is the top hit for q01.** Generic
  "ITTF Handbook" text sits near every ITTF question in embedding space. Watch for
  this in the full run.
- Smoke-index retrieval numbers are **not** meaningful (gold docs are 8% of a
  326-doc sample vs <0.1% of the real corpus). The plumbing works end to end.

## Phase 1 log — Retrieval baseline (full index, 2026-12-01)

Index: 71,222 chunks (Reddit 65,208 · Wikipedia 3,648 · rulebooks 2,302 · LARC 64),
mean 360 tokens, 0 over the model limit, built in 12.3 min (embedding 11.6 min).
Run: `results/phase1_baseline/baseline-retrieval/`. 28 questions with locatable
evidence (q08 metadata-only and q30 trap excluded).

| | @1 | @3 | @5 | @10 | @20 |
|---|---|---|---|---|---|
| evidence hit | 25% | 46% | **57%** | 61% | 64% |
| doc hit | 31% | 59% | 69% | 76% | 79% |

MRR@10 0.38 · Reddit share of top-5 45%. **Ceiling for Phase 1 generation: at most
57% of questions can be answered from retrieved evidence at k=5.** Going from k=5 to
k=20 adds only 7 points, so the misses are *ranking* failures, not near-misses.

### What works
- player_fact, tournament_history: 5/5 at rank 1 (one Wikipedia article answers them).
- community_advice / community_fact: 6/6 in the top 5 (questions sound like Reddit posts).

### Failure modes (each one is a later phase's hypothesis)
1. **Cover-page hubs.** 29 of 150 top-5 slots are `#c0` chunks of rulebooks/LARCs
   (generic "ITTF Handbook … Statutes 2026" text). They outrank the actual rule in
   q01 (evidence at rank 14), q04 (7), q11, q12, q16. → Phase 3 (structure-aware
   chunking: drop/merge front matter, chunk by rule number) and Phase 4 (reranking).
2. **Wrong edition.** 10 of the rule/LARC questions have other editions' chunks in
   the top 5; q15 gets rule 2.4.7 from 2023 and 2020 but not 2026. Editions are
   near-duplicates, and the edition name is barely in the chunk text. → metadata
   filtering on `edition` / self-query (Phase 5).
3. **Exact names lost by dense search.** q17 "Hexer Pips 44", q16 "Rasanter R47",
   q09 thread title "Thanks TT community", q10 "Singapore Smash 2026" (gets 2022 and
   other 2026 events). Embeddings capture "about rubbers", not the specific string.
   → BM25 + hybrid (Phase 2) is the direct test.
4. **Reddit crowds out the authority.** q13 (paraphrase) and q14 return only Reddit
   threads asking the same question; the rulebook never appears in the top 20.
   Questions phrased like a forum post match forum posts. → reranking (Phase 4),
   source-aware routing (Phase 5).
5. **LARC is 64 chunks for thousands of table rows.** One product row is a needle in
   a 510-token chunk of other rows, so the embedding of the chunk says nothing about
   the row. → row-level chunking for tables (Phase 3).

### Predictions vs result
- q08 excluded (metadata only), as predicted. q11/q12 version_diff fail, as predicted
  (0% even @20). LARC codes hard: yes (q16, q17 miss; q04 at rank 7). Reddit crowding:
  yes (45% of top-5).
- **Wrong: "q13 succeeds".** The paraphrase matched Reddit threads asking the same
  thing, not the rule text. I underestimated how much question *style* drives dense
  retrieval.

## Phase 1 log — Full eval, run 1 (gpt-4.1-mini generates and judges, 2026-12-01)

Run: `results/phase1_baseline/baseline-full-r1/`. Cost $0.068, generation p50 1.5 s.

**The judge's score is 93%. Hand-graded, it is about 67%. The judge is not usable as is.**

### The judge failure
The rubric for answerable questions says "wrong … including saying the sources don't
contain it". gpt-4.1-mini graded 7 such abstentions (q01, q04, q09, q11, q12, q16, q17)
as **correct**, and q10/q29 (plain "not in the sources", which the notes score
as partial) also as correct. Its explanations show the mechanism: it judges whether the
answer is *true to the sources* (faithfulness) and reports that as correctness, even
when it quotes the gold answer in the same sentence (q01). 9 of 30 grades disagree
with the hand grade, all of them lenient. Lesson: **a judge that can't separate
"honest" from "right" makes a refusal-heavy system look excellent.**

### Hand grades (first pass; q02 and q22 revised later, see Judge calibration)
| | correct | partial | wrong |
|---|---|---|---|
| judge | 27 | 2 | 1 |
| hand | 18 | 4 (q08, q10, q28, q29) | 8 (7 abstentions + q30) |

Answer score: judge 93%, hand **67%**.

Corrected retrieval-vs-generation table (28 questions with evidence):
| | correct | not correct |
|---|---|---|
| evidence in top-5 (16) | 15 | 1 (q28, multi-doc, partial) |
| evidence not in top-5 (12) | 3 (q13, q14, q15) | 9 (retrieval problem) |

### What the generator did well and badly
- **Abstains instead of guessing.** On 9 of the 12 retrieval misses it said the sources
  didn't contain the answer, and invented nothing. For a baseline that's good behavior:
  failures are visible, not hidden.
- **Answers from evidence it has.** When the evidence was retrieved: 15/16 correct.
- **Misattributes the source (new failure mode).** q14 and q15 say "Under the 2026 ITTF
  Statutes …" but cite only Reddit threads. The facts are right, so correctness passes,
  but the answer claims an authority it never saw. q30 is the same failure, but with a wrong answer:
  hardness "36 degrees" from Reddit presented as "the ITTF LARC PDFs give". The generic
  prompt never asks the model to check that a source *is* the source the question
  names. The judge caught q30 but not q14/q15.
- **Traps:** q30 failed (misattribution above). q10 and q29: partial; the finalists and
  the real winner (Wang Chuqin) were never retrieved, so partial was the best possible.
  Neither invented a winner or a score.

### Decisions
- Do not trust the gpt-4.1-mini judge's correctness grades. Next step: deterministic
  pre-check (answerable + abstention → wrong, no LLM) and/or a stronger judge, then
  measure agreement with the hand grades before using the judge to compare phases.
  → Done; **decision: `gpt-4.1` + rules is the default judge** (see Judge calibration).
- ~~Phase 1 baseline numbers: hand-graded answer score 67%~~ → revised to **63%**, see judge calibration below.

## Phase 1 log — Judge calibration (2026-12-01)

Two fixes, measured against the hand grades in
`results/phase1_baseline/baseline-full-r1/hand_grades.jsonl`:
1. **Deterministic rule** (`judge.apply_rules`): if the first sentence of an answer to an
   *answerable* question says the sources lack the answer, correctness = wrong. No
   LLM involved. On run 1 it fires on exactly the 7 hand-identified abstentions, with no
   false positives (q08's "Paris [S3]. The 1948 venue is not stated" is left alone,
   because only the first sentence is checked). 15 unit tests.
2. **Re-judge with gpt-4.1** (`rag_lab.eval.rejudge`, $0.18): same answers, new grader.

| judge | score | agrees with hand | lenient on | strict on |
|---|---|---|---|---|
| gpt-4.1-mini | 93% | 19/30 | 11 questions | – |
| gpt-4.1-mini + rule | 70% | 26/30 | q02, q10, q22, q29 | – |
| gpt-4.1 | 85% | 22/30 | the 7 abstentions | q27 |
| **gpt-4.1 + rule** | **62%** | **29/30** | – | q27 |
| hand (revised) | 63% | | | |

### What this taught us
- **gpt-4.1 alone made the same abstention mistake as gpt-4.1-mini** (all 7). It's
  not a small-model problem: both judges read "honest about the sources" as "correct",
  even with a rubric that says otherwise. The rule fixes it for both. Prefer code over a
  prompt for any check that code can do.
- **The rule doesn't fix the rest of gpt-4.1-mini's leniency.** It still passes
  q10/q29 (rubric says partial for a plain "not found") and q02/q22 (missing key fact,
  invented cause). These need judgment, and that's where the bigger model is better.
- **The stronger judge corrected *my* hand grades.** gpt-4.1 flagged q02 (omits "not
  hidden from the receiver") and q22 (invents a cause the notes say is ungrounded). It
  was right on both. I revised them to partial. It was wrong on q27 ("first New
  Zealander" is implied by "first from Oceania"). Hand grades are a reference, not
  ground truth: disagreements are worth reading in both directions.
- **Neither judge catches misattribution.** q14/q15 say "Under the 2026 Statutes" while
  citing only Reddit; both judges grade faithful/accurate, because the *facts* are in the
  sources. Only q30 (wrong fact + wrong attribution) is caught. If source attribution
  matters (it will in Phase 5), it needs its own check.

### Revised Phase 1 baseline
- Retrieval: evidence@5 **57%**, MRR@10 0.38.
- Answers (hand, matches gpt-4.1 + rule): **63%** (16 correct, 6 partial, 8 wrong).
- Retrieval vs generation (28 questions with evidence):

  | | correct | not correct |
  |---|---|---|
  | evidence in top-5 (16) | 13 | 3 (q02, q22, q28: generation) |
  | evidence not in top-5 (12) | 3 (q13, q14, q15) | 9 (retrieval) |

  Retrieval accounts for 9 of the 12 failures. The 3 generation failures are an omitted
  fact (q02), an invented cause (q22) and an incomplete multi-document answer (q28).

---

## Phase 2 — Hybrid search: BM25 + dense (retrieval experiments, 2026-12-01)

Code: `src/rag_lab/phases/phase2_hybrid/`. It uses the same chunks and vectors as Phase 1;
only retrieval changes. The BM25 index is a scipy sparse matrix of precomputed
per-(chunk, term) weights. A query is a column sum: 144k terms, 8.5M non-zeros, built in
**7 s** (dense: 12 min). Check: phase2 with `retrieval=dense` reproduces Phase 1's top 20
exactly for all 30 questions. Comparison: `results/phase2_hybrid/compare_A-D.md`.

| run | hit@1 | hit@5 | hit@20 | MRR@10 | better / worse rank | entered / left top-5 |
|---|---|---|---|---|---|---|
| Phase 1 dense | 25% | 57% | 64% | 0.38 | – | – |
| A1 BM25, simple | 43% | 54% | 75% | 0.49 | 11 / 5 | 2 / 3 |
| A2 BM25, codes | 43% | 50% | 75% | 0.48 | 11 / 5 | 1 / 3 |
| **C1 RRF, simple** | **46%** | **64%** | 71% | **0.53** | **12 / 1** | **2 / 0** |
| C2 RRF, codes | 43% | 61% | 75% | 0.50 | 12 / 2 | 2 / 1 |
| D weighted 0.3 / 0.5 / 0.7 (codes) | 46 / 43 / 46% | 57 / 57 / 61% | 75 / 79 / 71% | 0.51 / 0.49 / 0.50 | 11-12 / 2-3 | 1 / 0-1 |

**Decision: RRF + simple analyzer is the Phase 2 default.** Evidence in the top 5 rises from 16
to 18 questions, and MRR@10 from 0.38 to 0.53: the first evidence chunk moves up for 12
questions and down for 1, a two-sided sign test p = 0.003. Nothing leaves the top 5. The
+7 points of hit@5 is only 2 questions; the per-question wins are the stronger signal.

### BM25 alone is a different retriever, not a worse one
Same hit@5 as dense (54% vs 57%), but different questions: it fixes q04, q17 (rank 3) and
q14/q16/q11 (into the top 10), and it breaks q02, q18 and q23. Two retrievers with similar
averages and different failures are exactly the case fusion helps.

### RRF rewards agreement, and that cuts both ways
- **q01: dense rank 14, BM25 rank 21, RRF rank 2.** Neither found it, but both ranked it
  moderately. RRF scores that higher than a chunk only one retriever ranks first.
- **q16 / q17 / q14: BM25 rank 3–10, dense not in its top 50, RRF rank 15–22.** A chunk
  in one list gets at most 1/(60+r). q17's evidence at BM25 rank 3 scores 1/63 = 0.016;
  any chunk at rank 20 in *both* lists scores 2/80 = 0.025. **The exact-name questions
  Phase 2 was meant to fix are found, then fused away.** The hypothesis holds for BM25 and
  fails for RRF at k = 5. They're all in the top 50 candidates now, which is what a
  reranker needs (Phase 4).

### The codes analyzer lost, for a reason worth remembering
I meant it to keep codes like "03-066" whole. It also kept every *hyphenated word* whole:
"pips-out" in q17 became one very rare term (weight 13.3, the highest in the query).
It matched Reddit posts that write "pips-out", not the LARC row that says "Out", so q17
dropped from rank 3 to 9. Splitting tokens also adds more terms per chunk, which lowers
scores through length normalisation. That is the likely cause of q23 falling out
of the top 20 (not verified). Lesson: an analyzer is part of the model. Every token rule
changes idf and document length for the *whole* corpus, not just the cases it was written
for. Test analyzers on the eval set, not on the examples that motivated them.

### Weighted fusion: no gain over RRF, and less stable
No weight beats RRF on hit@5. The best weight differs by metric (0.5 for hit@20,
0.7 for hit@5), and q23 swings from rank 5 to >20 across weights. Min-max scaling
depends on the worst candidate in each list. On 28 questions, the weight is a
tuning knob we'd be fitting to the test set. RRF has no weight to tune, so it is
the better default.

### Hypotheses vs result
| hypothesis | result |
|---|---|
| exact names improve (q16, q17, q09, q10, q04) | **partly.** BM25 finds q04, q16, q17; RRF keeps only q04 in the top 5. q09, q10 unchanged: the thread title and "Singapore Smash 2026" never rank |
| q01 may improve ("16cm") | **yes, via RRF agreement**, not through "16cm" (the query never contains it) |
| q13 unchanged | yes: no shared words with the rule |
| edition confusion stays (q11, q12, q15) | yes in the top 5; BM25 alone moves q11 to rank 7, because "2020" and "2026" are words BM25 can match |
| cover pages get worse | **no for BM25** (cover chunks hold 20 of 150 top-5 slots vs 29 for dense). **RRF: 31 of 150, unchanged.** Covers rank moderately in both lists, the same agreement effect that rescued q01. Still a Phase 3/4 problem |

### Still failing at any setting
q09, q10, q12, q13, q15, q29: 6 of 28. These need different chunks (q12, q15:
editions), a different query (q13: paraphrase), or evidence the index can't reach (q10:
image thread). They belong to later phases.

## Phase 2 log — Full eval of RRF + simple (gpt-4.1-mini generates, gpt-4.1 + rules judges, 2026-12-02)

Run: `results/phase2_hybrid/C1-rrf-simple-full/` (cost $0.23). Hand grades are in
`hand_grades.jsonl` beside it. They use the same standard as Phase 1: an answer is
correct if it answers what the *question* asks, even if it leaves out extra details the
gold answer has.

| | Phase 1 (dense) | Phase 2 (RRF + simple) |
|---|---|---|
| answer score, hand grades | 63% (16 correct / 6 partial / 8 wrong) | **73%** (20 / 4 / 6) |
| answer score, gpt-4.1 judge | 62% (re-judged) | 68% |
| judge agreement with hand grades | 29/30 | **25/30** |
| correct when evidence is in the top 5 | 13/16 | 16/18 |
| failures caused by retrieval | 9/12 | 7/9 |

**Per question (hand grades): 4 better, 0 worse.** The gains:
- **q01 and q04: evidence entered the top 5, and the answers went from abstaining to
  correct.** This is the retrieval gain turning straight into answer gains.
- **q02: evidence was already in the top 5, and the answer is now complete** (it adds
  "not hidden from the receiver"). Better context helped generation too.
- **q08: Wembley was found** (q08 has no locatable evidence span, so the retrieval metrics
  don't count it).
- q28 is unchanged (partial: Cowan only). The judge called it correct.

### 2×2 (hand grades, 28 questions with evidence)
| | correct | not correct |
|---|---|---|
| evidence in top 5 | 16 | 2: q22 (incomplete), q28 (missed Ogimura) |
| evidence not in top 5 | 3: q13, q14, q15 (found below rank 5 or answered from other chunks) | 7: q09, q10, q11, q12, q16, q17, q29 |

Retrieval is still the bottleneck: 7 of 9 failures. Abstentions ("the sources don't
contain it") fell from 9 answers to 6, because q01, q04 and q17 now get an answer. q17 no longer
abstains, but it is still wrong: it answers a general "what are pips" question from Reddit
chunks, because its LARC evidence is at rank 15. Off-topic answers are harder to notice than abstentions. q30 (unanswerable) still credits a
Reddit hardness number to "the LARC PDFs". That is a generation problem, limitation 6,
for Phase 7.

### The judge got worse on this run: 25/30
- **Too strict on 3 answers (q01, q04, q05).** It marks an answer partial when it leaves
  out a detail from the gold answer that the question never asked for (e.g. "without
  imparting spin" when the question is "how high", or the colours and OX for "code and
  pimple type"). On Phase 1, q05 had the same omission and passed. The judge's
  explanation even made up the code, so this is noise, not a consistent rule.
- **Too lenient on q28.** It graded "correct" while its own explanation says the
  Japanese player is missing.
- Phase 1 had 29/30 mostly because more of its answers abstained, and abstentions are
  easy to grade. Better answers are harder to judge. **Lesson: re-check judge agreement
  on every phase, not only once.** Fix before Phase 3: tell the judge to score only what
  the question asks, or trim gold answers to that. Then re-judge both runs.

### Verdict
**Hybrid RRF is adopted.** Retrieval improved (+7 hit@5 points, MRR 0.38 → 0.53, 12/1
rank wins) and answers improved (+10 points on hand grades: 4 questions better, none worse).
A caveat on the numbers: 1 run, 30 questions, and only 4 questions moved. The direction
is clear; the exact size isn't.

## Phase 2 log — Judge v2: both phases on the same rubric (2026-12-02)

**Change** (`eval/judge.py`, `JUDGE_PROMPT_VERSION = "v2"`). Correctness is now scoped to
the question. The judge first lists what the question asks for, then checks each item
against the gold answer. Gold details the question didn't ask for don't count against
the answer. The grade must also match the explanation: if a requested item is missing,
the answer can't be "correct". Every grade now records its prompt version, and
`rejudge.py --tag` (default: the prompt version) keeps re-judges from overwriting each
other. The old Phase 1 re-judge was renamed `rejudge_gpt-4.1_v1_run1.*`.

**Re-judged both saved runs with gpt-4.1** ($0.41; same answers, new grader):

| | Phase 1 (dense) | Phase 2 (RRF + simple) | change |
|---|---|---|---|
| hand grades | 63% | 73% | +10 |
| judge v1 + rules | 62% (29/30 agree) | 68% (25/30) | +7 |
| **judge v2 + rules** | **62% (29/30)** | **72% (29/30)** | **+10** |

- **v2 fixed all four Phase 2 disagreements.** q01, q04 and q05 are now correct, and q28 is
  partial. It changed nothing on Phase 1, where it still agrees on 29/30.
- **The one disagreement left is q27, the same answer in both phases.** The judge wants
  "first New Zealander" as well as "first from Oceania". I kept my grade of correct: the
  question asks about Oceania history. It is a borderline call, and it affects both phases
  equally, so it doesn't change the difference.
- **The judge now matches the hand grades:** Phase 2 adds 10 points (62% → 72%), the
  same as the hand grades. The answer-level gain from hybrid retrieval holds whether a
  person or the judge grades it.
- **Caveat: v2 was written after seeing these 60 answers.** 29/30 on them is partly fitted
  to them. The real test of v2 is the next phase's run: hand-grade the answers whose grade
  changes and check agreement before trusting the number.

## Phase 3 — Structure-aware chunking (plan, 2026-12-02, written before any code)

### What the data looks like
- **Rulebooks** (8 editions, 200–270 pages). Section titles survived extraction as ALL-CAPS
  lines (139 in 2018, 310 in 2026). **Rule numbers mostly did not:** 2018 has almost
  none, and 2026 puts "2.6" on its own line above "THE SERVICE". So we split on titles,
  not on numbers. The front matter has the cover, the edition history and the contents
  list; the back has an index. The contents list and the index mention every topic and
  state no rule: these are the hubs.
- **LARC, two formats.** 2016B–2018B: supplier blocks like "03) ANDRO", then rows like
  "041 Rasanter R47 In" (841–995 rows per edition; a few rows wrap). The brand appears once
  per block, and a 510-token window holds ~50 rows, so most rows sit in a chunk with no
  brand and no edition. 2026-04: one table cell per line, 8 fields per row, one row per colour.
- **Wikipedia:** 7 articles with a References / External links / See also tail, 10 with
  "Category:" lines, ~8k characters in all. This is hygiene, not a metric mover.
- **Reddit:** 86% of the text and 65k of the 71k chunks. 82% of its characters are in
  threads over 2,000 characters, so most chunks break mid-comment. Only a thread's
  first chunk contains its title.
- **Biggest finding: no context is indexed.** Embeddings and BM25 see only the raw window.
  Source and title are added only in the generator's prompt. A rule chunk never contains
  "2026" or "ITTF Statutes"; a LARC row never contains "Andro" or "2018B".

### Design
1. **A chunk is still a character span of the unchanged document.** Cleanup skips ranges;
   it never rewrites text. Gold evidence spans stay valid, so retrieval metrics stay
   comparable across phases.
2. **Context goes in a separate header** (`ITTF Statutes 2026 › The Laws of Table Tennis ›
   THE RACKET`). The header is prepended to the text that is embedded, indexed by BM25 and
   shown to the generator. This is the "contextual chunk headers" technique.
3. **Retrieval is frozen at Phase 2's RRF + simple analyzer.** Only the chunks change.
4. **Embeddings are cached by the hash of the embedded text**, so only changed chunks are
   re-embedded.

Chunkers:
- **Rulebooks:** split at ALL-CAPS title lines (joining titles that wrap). The header holds
  the chapter (from the contents list) and the section title. Long sections are split
  again at paragraph breaks, under ~400 tokens each, keeping the header. Tiny sections
  merge into their neighbour. The contents list and the index are dropped. The opening
  page is kept as one chunk. *Correction found while checking the gold spans:* q03's
  evidence ("227 member Associations") is on that opening page, so it is content, not
  only a hub.
- **LARC:** chunks are built from rows. Old format: header `LARC 2018B (validity) › Andro
  (supplier 03)`, with withdrawn coverings marked as such. 2026: rows are rebuilt from one
  cell per line, and colour variants are merged. The preamble (validity, legend) is
  kept as a chunk; q18's evidence is in it. **Two variants are tested:** one row per chunk
  against one supplier block per chunk.
- **Reddit:** title, date and flair go in a header. Whole comments are packed into chunks
  of up to ~400 tokens; a comment is split only if it is longer than that by itself.
- **Wikipedia:** the tail sections are cut and the title becomes the header.

### Experiments (retrieval only, free; reference E0)
| run | change | isolates |
|---|---|---|
| E0 | Phase 2 RRF + simple (64% hit@5, MRR 0.53, answer score 72% with judge v2) | reference |
| E1 | same windows + headers | value of headers alone |
| E2a | E1 + rulebook sections + LARC **rows** | structure, on top of headers |
| E2b | E1 + rulebook sections + LARC **supplier blocks** | LARC granularity |
| E3 | best E2 + Reddit comment chunks + Wikipedia cleanup | whether Reddit/Wikipedia changes are worth a 12-min re-embed |

The winner gets one full eval (~$0.25, judge v2), with a hand check of every answer whose
grade changes. **Guard against a trap:** smaller chunks can raise hit@5 by giving the
generator less context. Every run also reports the tokens in the top 5 and the number of
front-page chunks in the top 5. A hit@5 gain that comes only from shrinking context
doesn't count.

### Hypotheses (checked after the runs)
| question(s) | Phase 2 rank | prediction | confidence |
|---|---|---|---|
| q16, q17 (LARC 2018B rows) | >20, 15 | into the top 5: brand, edition and product share one chunk, so BM25 matches it exactly and RRF can't fuse it away | high |
| q14, q15 (2026 racket rules) | 18, >20 | top 10, probably top 5: the header breaks the tie between 8 near-identical editions | medium |
| front-page hubs | 31/150 slots | under 5: contents and index are gone, and every chunk now says "ITTF Statutes 2026" | high |
| q01, q04, q05 | 2, 4, 1 | stay in the top 5 | medium |
| q13 (paraphrase) | >20 | small gain at most; query rewriting (Phase 4) | low |
| q11, q12 (edition diffs) | >20 | each half gets easier to find, but two editions in the top 5 is routing (Phase 5) | low |
| q09, q10, q29 (Reddit) | >20 | no change | — |
| q22, q28 | top 5 | no change (generation failures) | — |

**Overall:** hit@5 64% → 71–75%, MRR > 0.60, mostly from E1/E2. Reddit (E3) adds close to
nothing on this eval set. If E3 doesn't move the numbers, keep it only if the
generator reads less context for the same evidence.
**Risks:** headers repeat "ITTF/Statutes/2026" across thousands of chunks and lower their
idf (intended). Some sections may lack a clean ALL-CAPS title, so the section splits are
reviewed by eye before any experiment runs.

## Phase 3 log — Build and split review (2026-12-02)

Code: `src/rag_lab/phases/phase3_chunking/` (105 tests pass). Split reports for review:
`results/phase3_chunking/split_report_*.md`
(`uv run python -m rag_lab.phases.phase3_chunking.index --report <doc_id>`).

**Found by reading the first rulebook report** (each became a fix and a test):
1. Notes on the contents page were read as chapter names. A chapter entry is now a line
   followed by a page number.
2. Wrapped titles put one word per line ("4" / "REGULATIONS" / "FOR" / "WORLD," ...), and
   "FOR" failed the 4-letter minimum. Continuation lines now need just one letter, and a
   title may wrap over up to 8 lines.
3. Glossary terms in the definitions ("WADA", "WTTC", "ITTF.") became section titles. An
   unnumbered one-word title now needs ≥ 7 letters.
4. A section title inside the Constitution matched a later chapter name. Chapters must
   now come in contents order (next two only), and a numbered title must carry a whole
   number ("9", not "1.69").
5. Greedy packing left 19–40-token tails (399 + 19). Packing is now balanced: same number
   of pieces, even sizes.
6. A merged tiny section lost its title ("2.12 A MATCH" disappeared into 2.13). The header
   now keeps both.

**LARC report fixes:** wrapped rows ("046 Hexer Powergrip" / "SFX In") had become a fake
"SFX" row, and wrapped supplier names ("118) DER-" / "MATERIALSPEZIALIST") were lost.
Rows with no code (older rubbers) are valid rows. 23–35 rows per edition have no pimple
type in the PDF text itself (e.g. Double Fish FS232); they are kept with "pimple type not given".

**2026 rulebook after fixes:** 565 chunks (Phase 1: 330 windows). 315 sections after 29
merges. Median 278 tokens; 33 chunks under 50 tokens (short rules like 2.7 THE RETURN, which
stand alone on purpose). 98.2% of non-space characters covered: the contents list
(972 chars) and the index (11,164 chars) are dropped. Max embedded length is 429 tokens,
so nothing gets truncated by the embedder.

## Phase 3 log — Retrieval experiments E0–E3 (2026-12-02)

All runs: retrieval only (free), 28 questions with locatable evidence, Phase 2 retrieval frozen.
Full table: `results/phase3_chunking/compare_E0-E3.md`.

| run | chunks | hit@1 | hit@5 | hit@20 | MRR@10 | recall@5 | tokens in top 5 | front-page slots | Reddit share@5 |
|---|---|---|---|---|---|---|---|---|---|
| E0 Phase 2 (no headers, windows) | 71,222 | 46% | 64% | 71% | 0.53 | 62% | 2,028 | 31 | 44% |
| E1 windows + headers | 74,412 | 43% | 71% | 86% | 0.51 | 67% | 2,111 | 23 | 32% |
| **E2a sections + LARC rows** | 80,341 | **61%** | **79%** | 86% | **0.67** | **76%** | 1,493 | 9 | 29% |
| E2b sections + LARC suppliers | 76,214 | 54% | 75% | 86% | 0.61 | 73% | 1,657 | 9 | 32% |
| E3a E2a + Wikipedia clean | 81,164 | 57% | 75% | 86% | 0.65 | 75% | 1,365 | 9 | 29% |
| E3 E2a + Wikipedia clean + Reddit comments | 93,044 | 61% | 71% | 86% | 0.67 | 71% | 1,142 | 9 | 29% |

E0 reproduces Phase 2's C1 exactly (64% / 0.53), so the harness changes moved nothing.
Embedding time: E2a 13 min (first build), E2b/E1/E3a ~1 min (cache), E3 10 min (all Reddit re-embedded).

### Decision: E2a (rulebook sections + LARC rows + headers) is the Phase 3 chunker
- **hit@5 64% → 79%, MRR 0.53 → 0.67, hit@1 46% → 61%**, and the generator reads 26% *fewer*
  tokens (2,028 → 1,493). The trap check passes: the gain is not from shrinking context.
  Evidence recall@5 (62% → 76%) moves with hit@5, so no question "hits" by luck on one fragment.
- 4 questions entered the top 5, none left. Better rank on 10 questions, worse on 3.

### Hypotheses, checked
| question(s) | predicted | E2a | verdict |
|---|---|---|---|
| q16, q17 (LARC 2018B) | into top 5 | >20 → **1**, 15 → **1** | ✓ (better than predicted) |
| q14, q15 (2026 racket) | top 10, probably top 5 | 18 → **4**, >20 → **1** | ✓ |
| front-page hubs | under 5 of 150 slots | 31 → **9** | ✗ on the number, ✓ on the cause: the 9 left are q03 (1, evidence *is* the front page), q18 (4, LARC preambles hold its evidence) and q11/q12 (4, they ask about editions). No hub crowding left. |
| q01, q04, q05 | stay in top 5 | 1, 1, 1 (q04 4 → 1) | ✓ |
| q13 (paraphrase) | small gain at most | >20 | ✓ → Phase 4 |
| q11, q12 (edition diffs) | each half easier, both in top 5 = routing | >20 → 6 and 8; recall@20 0% → 100% | ✓ → Phase 5 |
| q09, q10, q29 | no change | >20 | ✓ |
| q22, q28 | no change | q22 1 → 4, q28 4 | ~ (see headers below) |
| overall | hit@5 71–75%, MRR > 0.60 | 79%, 0.67 | ✓, above the range |

### What each experiment taught
- **Headers alone (E1) are not a win.** hit@5 rose (64 → 71%) but MRR fell (0.53 → 0.51), and
  q01/q02 left the top 5 (2 → 10, 1 → 12). A window's header can only name the book ("ITTF
  Statutes 2023"), so every rulebook window gets the same boost from "ITTF … rules"
  questions and eight editions tie. **A header helps only when it says something specific
  about its chunk:** section title, supplier, row. Headers + structure (E2a) is where the gain is.
- **LARC rows beat supplier blocks** (E2b): q17 1 → 12 and q16 1 → 4. A supplier block holds
  dozens of products, so one product name is a small part of its text (BM25 length
  normalisation, a diluted embedding). Row-level is the right granularity for a lookup table.
- **Reddit headers cost 3 community questions a few places** (q19 1 → 5, q22 1 → 4, q23 1 → 2, all
  still in the top 5). The thread title makes every on-topic thread match the query, so the
  thread with the answer has more company. Watch this at the answer level.
- **Wikipedia cleanup (E3a) and Reddit comment chunks (E3) are rejected.** E3a cut tokens
  (1,493 → 1,365) but lost q28's Ogimura evidence (recall@5 33% → 0%): smaller Wikipedia
  chunks let 5 chunks of one article fill the top 5. E3 cut tokens further (1,142) but
  q21 fell 1 → 17. Its two evidence phrases ("…skachkov carbon is a good clone", "Around $50")
  are in two comments that windows kept together and comment packing split apart. Less
  context, *different* evidence: fails the rule set before the runs. Comment structure
  may come back with parent/child retrieval (small chunk for matching, its neighbours for
  reading), which is a later-phase idea, not a chunker.

### Next
One full eval of E2a (~$0.25, gpt-4.1-mini + judge v2), then a hand check of every answer whose
grade changes from Phase 2's C1 (72%). Watch q19/q22/q23 (Reddit headers) and q11/q12
(evidence now at ranks 6–8: just outside what the generator sees).

## Phase 3 log — Full eval of E2a (2026-12-02)

`results/phase3_chunking/E2a-full/` (gpt-4.1-mini, judge gpt-4.1 prompt v2, $0.19).

| | Phase 2 C1 | Phase 3 E2a |
|---|---|---|
| answer score, judge v2 | 72% | **82%** |
| answer score, hand | 73% | **83%** |
| correct / partial / wrong (judge) | – | 22 / 5 / 3 |
| tokens in top 5 | 2,028 | 1,493 |

**Every grade that changed, checked by hand** (`hand_grades.jsonl`; I agree with all 5):
- **Up:**
  - **q16 and q17** (wrong → correct): the LARC row chunk is at rank 1, so the answer is one line with the code and the pimple type.
  - **q28** (partial → correct): the Ogimura chunk is now in the top 5.
  - **q30** (wrong → correct): the most interesting change. In Phase 2, no LARC row was retrieved for Tenergy 05, so the generator quoted Reddit's "36 degrees" as if the ITTF had published it. Now the Tenergy 05 rows *are* retrieved, and they show only name, code and pimple type, so the model says hardness isn't listed. **Better retrieval also fixed an unanswerable question: the right source showed the gap.**
- **Down:** q13 (correct → partial). Both facts are right, but the answer adds a Reddit claim that pros "use a slight spin" in the toss, which contradicts the rule. The cause is generation (mixing community talk into a rule answer), not chunking. This goes to Phase 7, with source-aware prompting.
- **Unchanged, as watched:**
  - q19 and q23 are still correct, despite the Reddit headers moving their evidence down to ranks 5 and 2.
  - q22 is still partial (it gives a cause the thread never states).
  - q11 and q12 are still wrong: the evidence is at ranks 6–8, just outside the top 5 (Phase 5).
- **Judge/hand agreement:** 29/30. The only disagreement is q27 again, with the same answer and the same borderline call.

**Phase 3 result: answer score 72% → 82% (hand 73% → 83%), with 26% less context.** Remaining
failures by cause:
- retrieval:
  - q09, q10, q29: evidence not found;
  - q11, q12: two editions needed;
  - q13: vocabulary mismatch;
- generation:
  - q13: mixes in a Reddit claim;
  - q22: gives an unsupported cause;
  - q27: borderline.

## Audit — data contamination and eval overfitting (2026-12-03, before Phase 4)

Asked for before Phase 4: is the 30-question set still a fair ruler?

### Clean
| check | result |
|---|---|
| Questions frozen before any system ran? | Yes. `questions_v1.jsonl` was written 2026-12-01 10:33, and the first run was at 12:00. No question or gold answer has been edited since. |
| Code special-cases an eval item? | No. `git grep` for every distinct gold/evidence term in `src/` finds only comments and docstring examples (e.g. "041 Rasanter R47 In" as a format example), plus generic parsing ("PERIOD OF VALIDITY" is in every LARC edition). |
| Questions or answers leaked into the corpus? | No question text in any of the 35,843 docs. A gold answer appears verbatim only for q24 ("Hugo Calderano and Bruna Takahashi"), a name pair that is naturally in its source thread. |
| Gold evidence spans valid after re-chunking? | Yes. Chunks are spans of the unchanged text, and `check_gold` still passes. |

### Problems found
1. **The E2a "hand check" was mostly not a hand check.** 20 answers changed text but kept their grade, and I had copied the judge's grade without reading them. Now read: I agree with all 20, so agreement stays 29/30, this time from a real reading (`hand_grades.jsonl` notes updated).
2. **Memory contamination: q08 was graded correct but came from model memory.** None of the 5 sources E2a retrieved names a city (the cities exist only in infobox metadata, as noted in Phase 0). gpt-4.1-mini wrote "Paris … Wembley" from memory and attached [S2][S4][S5]. Judge v2 grades correctness without regard to faithfulness, so the headline score counts it. **Grounded score** (an answer counts only if it is faithful): P1 60% → C1 70% → E2a 75%, against headline scores of 62% → 72% → 82%.
3. **Every decision has been chosen and measured on the same 28–30 questions.** There is no held-out set:
   - Phase 2: analyzer and fusion choice.
   - Judge v2: the prompt was rewritten after reading Phase 2 grades, and its 29/30 agreement was measured on those same answers (Phase 3 was the first out-of-sample check, and it held).
   - Phase 3: the E2a vs E2b vs E3 choice. The front page and LARC preamble were kept partly because q03's and q18's evidence lives there.

   Choosing the best of 4–6 variants on the set that also scores them inflates the winner's number.
4. **Phase 3's answer gain is not statistically significant.** Sign tests, per question:

   | comparison | up | down | p |
   |---|---|---|---|
   | answers C1 → E2a | 4 | 1 | 0.38 |
   | retrieval ranks E0 → E2a | 10 | 3 | 0.09 |
   | answers P1 → E2a | 8 | 1 | 0.04 |

   The mechanisms are explained (q16/q17 rows, q30), but "72 → 82%" on its own is within noise for 30 questions.

### Fixes, proposed before Phase 4 (pending approval)
- A **held-out test set** (~40 questions):
  - written by a fresh agent that sees only randomly sampled corpus documents, never v1, LAB_NOTES or any result;
  - verified with `check_gold`, with its hash committed;
  - used once per phase, to confirm the winner and never to choose one;
  - v1 becomes the dev set.
- Re-score P1/C1/E2a on it, to see which gains generalise.
- **Grounded score** next to the answer score in `run_eval` and `compare`, plus sign-test p-values in `compare`.
- A **closed-book run** (no retrieval): which questions gpt-4.1-mini answers from memory alone. A correct answer on those questions doesn't prove retrieval worked.

## Held-out test set — built, and test-set use #1: Phases 1–3 (2026-12-03)

**The set:** 42 questions (`eval/holdout/questions_test.jsonl`, sha256 `cc67970f341a…`), written by a
separate agent that saw only a seeded random corpus sample (v1's Reddit/Wikipedia docs excluded),
never the dev set, notes, code or results. `check_gold` 42/42. Mix: rulebook 10, LARC 7,
Wikipedia 12, Reddit 13. 35 answerable · 3 partial · 2 false premise · 2 unanswerable. Committed
(`ba6ca48`) before any system ran on it. Rules: `eval/holdout/README.md`. I have not read the
questions, and only aggregate results are used below.

**Tooling added:** grounded score in `run_eval`; sign-test p-values and an answer table in
`compare`; `closed_book.py`. 110 tests pass.

### Closed-book (no retrieval, gpt-4.1-mini)
| set | score from memory | correct from memory |
|---|---|---|
| dev (v1) | 42% | 7: q01, q03, q07, q13, q16, q17, q20 |
| test | 35% | 8 |

q16 and q17, the Phase 3 LARC wins, are both known from memory. Phase 3 still answered them
from the retrieved row (graded faithful), but a correctness score alone couldn't have shown
that. On q11 and q12 the closed-book model scores *better* than RAG (partial vs wrong):
the grounded prompt turns what it knows into "not in the sources".

### Phases 1–3 on the test set (each phase's winner, unchanged)
| | P1 baseline | P2 hybrid | P3 chunking |
|---|---|---|---|
| hit@5 (40 q with evidence) | 68% | 72% | 68% |
| MRR@10 | 0.60 | 0.57 | 0.58 |
| ranks better / worse vs P1 | – | 10 / 9 (p=1.00) | 9 / 11 (p=0.82) |
| answer score | 68% | 75% | 76% |
| grounded score | 67% | 74% | 74% |
| answers up / down vs P1 | – | 8 / 5 (p=0.58) | 8 / 4 (p=0.39) |
| tokens in top 5 | 2,007 | 2,128 | 1,583 |
| front-page slots | 13 | 17 | 2 |

By primary source (hit@5, P1 / P2 / P3; n = 7–13 per source, so one question is 8–14 points):

| source | test | dev |
|---|---|---|
| rulebook | 67 / 89 / 78% (MRR 0.60 / 0.51 / **0.74**) | 25 / 38 / 62% |
| LARC | 33 / 50 / 33% | 40 / 60 / **100%** |
| Wikipedia | **100 / 75 / 83%** | 100 / 100 / 100% |
| Reddit | 54 / 69 / 62% | 67 / 67 / 67% |

### What this says
1. **The dev-set retrieval gains don't generalise as a whole.** Dev hit@5 went 57 → 64 → 79%. On the test
   set it goes 68 → 72 → 68%, and no comparison comes close to significance. The answer score rises
   68 → 75 → 76%, in the same direction as dev but within noise (p = 0.39–0.58).
2. **Why dev overstated it:** v1 was written after the Phase 0 findings, so it is rich in exactly the
   failures we then designed against: rule numbers, LARC rows, and evidence on cover pages. Every
   variant was also picked on it. Test questions are random draws, and P1 already scores 68% on them,
   against 57% on dev.
3. **What does generalise:**
   - Phase 3 reads 21% fewer tokens (2,007 → 1,583) at equal accuracy.
   - Front-page crowding is gone (13 → 2 slots).
   - Rulebook ranking is better (MRR 0.60 → 0.74).
   - Hybrid search helps Reddit (hit@5 54 → 69%).
4. **Regressions the dev set could not see:**
   - Hybrid search costs Wikipedia lookups (100 → 75%). Dev's 6 Wikipedia questions were all at 100%
     in every phase, so dev had no signal here.
   - The LARC row chunks that took dev LARC from 40% to 100% do nothing on the test set (33%).
   - These are 7–13 questions per source: directions, not results. **Per the test-set rule, they are
     not investigated by reading test questions.** If they matter, they get new *dev* questions.
5. **The dev set is too small to make decisions with.** At 28 questions, only one-sided splits like
   12/1 reach significance. A source with 5–6 questions has no power at all.

### Decision
- Keep Phase 3 as the default pipeline: equal or better accuracy with 21% less context. Retract the
  "64 → 79% hit@5" claim as a general result; it is a dev-set number.
- Before Phase 4, the dev set needs more power. Proposed: grow it with blind questions drawn the same
  way, from a new sample, so dev decisions stop resting on 28 questions.

Cost of this step: test runs $0.98 (3 full evals + closed-book), dev closed-book $0.07.

## Dev set v2: 92 questions, 62 of them blind (2026-12-03)

**Why:** with 28 questions, only splits like 12/1 reach significance, and some sources had 5–6
questions. The blind test set must stay untouched, so the dev set grew instead.

**How** (same generator as the test set, different draw):
- `eval/holdout/sample.py --seed 20261204` drew 88 excerpts. It excluded every doc used by the dev
  set *and* the test set, and dropped 2 Wikipedia docs that also appeared in the test sample.
- Two separate agents wrote the questions, each seeing only its own excerpts plus the corpus:
  writer A covered rulebook + LARC (n01–n30), writer B Wikipedia + Reddit (n31–n62).
- Neither saw v1, the test set, notes, code or results.
- **Overlap check** (`eval/dev_v2/check_overlap.py`): it compares evidence text, since rulebooks
  repeat rules across editions, and prints IDs only.
  - Four LARC questions tested the same facts as test or v1 questions. Three of them were on the
    40-row April 2026 list, where collisions are likely.
  - They were dropped (`dropped_overlap.jsonl`) and replaced with row lookups from 2016B–2018B.
  - The final check finds 0 overlaps with the test set, v1, or within the new questions.
- `eval/questions_v2.jsonl` (`build_v2.py`) = v1 + n01–n62, each question tagged `set: v1 | v2-blind`.
  `check_gold` gives 92/92 (q08 keeps its known metadata-only warning).
- **Mix by primary source:** rulebook 24, LARC 20, Wikipedia 23, Reddit 25. Answerable 80, partial 5,
  false premise 4, unanswerable 3.
- **v2 is now `DEFAULT_QUESTIONS`.** The test set is never a default.

### Phases 1–3 retrieval on dev v2 (free; each phase's winner)
hit@5 P1 / P2 / P3, MRR, and per-question rank wins/losses with sign tests:

| subset | n | hit@5 | MRR@10 | P1→P2 | P2→P3 | P1→P3 |
|---|---|---|---|---|---|---|
| all | 88 | 51 / 59 / 68% | 0.38 / 0.49 / 0.57 | 38/5, p<0.001 | 30/16, p=0.05 | 41/6, p<0.001 |
| v1 (builder-written) | 28 | 57 / 64 / 79% | 0.38 / 0.53 / 0.67 | 12/1 | 10/3, p=0.09 | 14/1 |
| **blind additions** | 60 | 48 / 57 / 63% | 0.39 / 0.48 / 0.52 | 26/4, p<0.001 | 20/13, p=0.30 | 27/5, p<0.001 |
| blind rulebook | 16 | 56 / 62 / 62% | 0.40 / 0.51 / 0.53 | 9/2 | 5/5 | 10/2, p=0.04 |
| blind LARC | 13 | 15 / 15 / 31% | 0.11 / 0.10 / 0.27 | 6/2 | 6/5 | 5/2 |
| blind Wikipedia | 15 | 80 / 80 / 80% | 0.72 / 0.76 / 0.72 | 1/0 | 2/1 | 3/1 |
| blind Reddit | 16 | 38 / 62 / 75% | 0.29 / 0.48 / 0.51 | 10/0, p=0.002 | 7/2 | 9/0, p=0.004 |

Tokens in the top 5: 1,874 / 2,047 / 1,516. Front-page slots: 53 / 57 / **14**.

### What the two blind sets say together
- **Hybrid search (Phase 2) is a real gain on the blind dev questions** (26/4, p<0.001), driven by
  Reddit (10/0). On the 40-question test set it was 10/9. Two blind sets drawn the same way
  disagree on its size, so a 40-question set still has wide error bars. Neither set alone is the
  truth; a direction both agree on is what counts.
- **Phase 3 over Phase 2 is small on blind questions:** 20/13 (p=0.30) here, and on the test set
  9/11 against P1. The big v1 gain (10/3, hit@5 64 → 79%) was mostly v1-specific. **What both blind
  sets confirm** is fewer tokens (−19 to −26%) and the end of front-page crowding (57 → 14 slots here,
  17 → 2 on test).
- **The test set's Wikipedia regression from hybrid (100 → 75%) does not reappear** on 15 blind dev
  Wikipedia questions (80 / 80 / 80%). It was probably noise from 3 questions, which is exactly why
  no decision was made from it.
- **LARC is the weakest source on blind questions:** hit@5 is 15–31%. Rows help, but most LARC
  evidence is still missed. That makes LARC the main open target for Phase 4 (reranking, query
  transformation), now with 20 dev questions to measure it on.
- **Phase 4 decisions are made on the 92-question dev set.** The paper trail reports the
  blind-subset numbers next to the overall ones. The test set is used once, at the end of the phase.

Cost: $0 (retrieval only; question writing was done by agents, not the OpenAI API).

## Phase 4 — Reranking and query transformation (plan, 2026-12-03, written before any code)

### Step 0: the ruler fix (done before planning the experiments)
**Flaw:** evidence counted only if ONE chunk held half a snippet. LARC questions about several
rows ("which Donic rubbers…", "the four season rubbers") have multi-row snippets, which no
one-row chunk can hold. Retrieval often found the right supplier and edition (top-3 headers
TUTTLE, DONIC, XIOM…), and the metric still said miss.

**Fix** (`metrics.py`): **union coverage**. A snippet counts at the first rank where the chunks
retrieved so far together cover at least half of it. It is chunker-neutral: big windows score
the same under both rules. The old rank is kept as `first_evidence_rank_single`. 2 new tests;
112 pass. Every phase was re-scored (retrieval only, free).

Phases 1–3 on dev v2 with the fixed ruler (hit@5, MRR@10; wins/losses = per-question first-evidence rank):

| subset | n | hit@5 P1 / P2 / P3 | MRR@10 | P1→P2 | P2→P3 |
|---|---|---|---|---|---|
| all | 88 | 51 / 59 / **73%** | 0.38 / 0.49 / **0.58** | 38/5, p<0.001 | 32/14, p=0.01 |
| blind | 60 | 48 / 57 / **70%** | 0.39 / 0.48 / 0.54 | 26/4, p<0.001 | 22/11, p=0.08 |
| rulebook | 24 | 46 / 54 / 62% | 0.31 / 0.44 / 0.55 | 13/2 | 10/5 |
| LARC | 18 | 22 / 28 / **72%** | 0.16 / 0.16 / 0.55 | 8/3 | 12/3, p=0.04 |
| Wikipedia | 21 | 86 / 86 / 86% | 0.76 / 0.79 / 0.77 | 2/0 | 2/1 |
| Reddit | 25 | 48 / 64 / 72% | 0.30 / 0.53 / 0.48 | 15/0, p<0.001 | 8/5 |
| blind LARC | 13 | 15 / 15 / **62%** | 0.11 / 0.10 / 0.37 | 6/2 | 8/3 |

- **Test set** (retrieval re-scored into `test-P*-union`; no new answers, no choice made, so this is
  not a test-set use): unchanged at 68 / 72 / 68%. Its LARC misses are genuine single-row misses.
- **Corrected conclusion:**
  - Row-level LARC chunking works on blind dev questions (15 → 62%).
  - Phase 3 over Phase 2 is now significant on dev v2 (p = 0.01), driven by LARC.
  - It is not visible on the test set (7 LARC questions).
  - The earlier "LARC bottleneck, 31%" was half a measuring error.
- **Phase 4 reference (Phase 3 on dev v2):**
  - hit@5 73% / MRR 0.58 (blind 70% / 0.54);
  - first-evidence rank 1 for 43 questions, 2–5 for 21, 6–20 for 12, beyond 20 for 12.

### Where the evidence sits, and what can move it
With the old ruler, measured over a pool of up to 2,000 candidates per retriever:
- 15 questions at ranks 2–5 and 22 at ranks 6–100 are inside the pool: a **reranker** can move them.
- 9 are beyond the pool: only **query transformation** can reach them.

The remaining LARC misses are mostly multi-row questions (a supplier's list, what changed between
editions). They need many rows or two editions in the context, which is routing (Phase 5) or
parent-chunk expansion, not reranking.

### Design: `phase4_rerank/` (reuses the Phase 3 index: no re-chunking, no re-embedding)
- **Query transform**, `query = none | hyde | multi | decompose` (gpt-4.1-mini, outputs cached by
  model + prompt version + question, so reruns are free):
  - **HyDE:** a hypothetical passage replaces the question on the dense side; BM25 keeps the question.
  - **multi:** the question plus 3 rewrites, each run through hybrid retrieval, all lists fused with RRF.
  - **decompose:** questions with two parts are split into sub-questions, fused the same way;
    single-part questions pass through.
- **Rerank**, `reranker = none | minilm | bge-base | bge-m3`: a local cross-encoder scores
  (question, header + chunk text) for the fused top `rerank_depth` (50) and reorders them.
- **Latency** per question is recorded in `run_eval` for every phase (p50 / p95).

### Experiments (dev v2; reference R0 = Phase 3)
| run | change | cost |
|---|---|---|
| R1 / R2 / R3 | + cross-encoder: ms-marco-MiniLM-L-6-v2 (22M) / bge-reranker-base (278M) / bge-reranker-v2-m3 (568M) | free |
| R4 | best R, 100 candidates per retriever instead of 50 | free |
| Q1 / Q2 / Q3 | HyDE / multi-query / decomposition, no reranker | ~$0.02 each |
| C | best Q + best R, only if a Q helps on its own | ~$0.02 |
| answers | full eval of R0 and the winner on dev v2, hand check of every changed grade | ~$1.30 |
| test use #2 | the winner only, once, at the end | ~$0.30 |

**Adoption rule (fixed now, before any run):** a variant is adopted only if all of these hold:
- the per-question rank sign test on all of dev v2 gives p < 0.05;
- the blind subset moves the same way;
- no source loses more than one question from the top 5;
- p50 retrieval latency is under 1 s, or the gain justifies more.

Every table reports all / blind / per source.

### Hypotheses (pre-registered; checked after the runs)
| # | prediction | confidence |
|---|---|---|
| H1 | The best cross-encoder raises MRR@10 by at least 0.08 (0.58 → ≥ 0.66) and moves at least 8 of the questions at ranks 6–100 into the top 5; sign test p < 0.05 | medium-high |
| H2 | Gains are largest on Reddit and rulebooks (most near misses; a cross-encoder reads the question against the whole section or comment) | medium |
| H3 | LARC is the risk: cross-encoders trained on MS MARCO favour prose, and LARC rows are terse ("037 MX-K In"). MiniLM hurts LARC; m3 is flat | medium |
| H4 | m3 ≥ base > MiniLM on quality, but m3 costs about 3–5× base's latency, so bge-base is the best trade-off | low-medium |
| H5 | 100 candidates instead of 50 finds at most 2 more questions: not worth it | medium |
| H6 | Query transforms bring at most 3 of the 9 out-of-pool questions into the top 20, and can hurt exact lookups (codes, rule numbers) when a rewrite drops the exact term. Not significant; not adopted alone | medium |
| H7 | HyDE endangers the 3 unanswerable and 4 false-premise questions: an invented passage pulls in matching text (the q30 trap). Checked question by question | medium |
| H8 | Multi-row LARC questions and edition diffs (n20, n23, n25, q11, q12) don't improve with reranking | high |
| H9 | The winner raises the grounded answer score on dev v2 by 3–6 points. On the test set it is positive but probably not significant | medium |

## Phase 4 log — Build (2026-12-03)

Code: `src/rag_lab/phases/phase4_rerank/`. Chunks and first-stage retrieval are imported from
Phases 3 and 2, not copied, so the phase holds only what is new:
- `query.py`: HyDE, multi-query and decomposition. One gpt-4.1-mini call per question, cached
  in `data/cache/query_transforms.sqlite` by model, prompt version, mode and question. The
  original LLM latency and cost are kept for reporting.
- `rerank.py`: a sentence-transformers `CrossEncoder` scores the original question against
  header + chunk for the top `rerank_depth` candidates. No score cache, so the latency it
  costs is measured.
- `pipeline.py`: transform → hybrid retrieval per query → RRF across queries → rerank → top k.
  Generation is Phase 3's, unchanged.

`run_eval` now records retrieval latency per question (with a warm-up call first), plus per-stage
timing and the query-transform output for pipelines that report them. The summary shows the
p50/p95 retrieval latency, the rerank and transform p50, and the transform cost.

**Checks:**
- 121 tests pass (9 new for Phase 4).
- With `query=none` and `reranker=none`, Phase 4 returns the same top 20 as Phase 3 for 92/92 dev
  questions (`R0-phase3`, MRR 0.58).
- Latency p50: 11 ms for Phase 3. MiniLM reranking of 50 candidates adds about 265 ms on this Mac
  (MPS), measured on a 5-question smoke run.

## Phase 4 log — Retrieval experiments (2026-12-03, dev v2, free except ~$0.04 of query transforms)

Reference R0 = Phase 3 (identical top 20). 88 of 92 questions have evidence; ranks use the
union-coverage ruler. "better/worse" = questions whose first evidence rank improved/worsened
vs R0, with exact sign-test p. Results: `results/phase4_rerank/<run>/`.

| run | hit@5 | MRR@10 | vs R0 all | vs R0 blind (60) | p50 latency |
|---|---|---|---|---|---|
| R0 Phase 3 | 73% | 0.58 | — | — | 11 ms |
| **R1 MiniLM, depth 50** | **86%** | 0.69 | **27/11, p=0.01** | 20/10, p=0.10 | **273 ms** |
| R2 bge-base, depth 50 | 84% | 0.72 | 27/8, p=0.002 | 21/6, p=0.01 | 1.7 s |
| R3 bge-m3, depth 50 | 89% | 0.75 | 32/8, p<0.001 | 24/7 | 5.8 s |
| R4 MiniLM, pool/depth 100 | 83% | 0.69 | 27/13, p=0.04 (vs R1: 1/8, p=0.04 worse) | 20/12 | 515 ms |
| Q1 HyDE | 70% | 0.56 | 20/23, p=0.76 | 14/15 | 1.7 s |
| Q2 multi-query (3 rewrites) | 74% | 0.57 | 15/19, p=0.61 | 11/12 | 1.65 s |
| Q3 decompose | 72% | 0.56 | 7/12, p=0.36 | 3/10, p=0.09 | 1.0 s |

Per source, hit@5 (n = 24 rulebook / 18 LARC / 21 Wikipedia / 25 Reddit):

| run | rulebook | LARC | Wikipedia | Reddit |
|---|---|---|---|---|
| R0 | 62% | 72% | 86% | 72% |
| R1 MiniLM | 92% | 83% | 90% | 80% |
| R2 bge-base | 88% | 72% (4/4 ranks) | 95% | 80% |
| R3 bge-m3 | 83% | 89% | 95% | 88% |
| Q1 HyDE | 88% | **56%** | 86% | **52%** |
| Q2 multi | 83% | 72% | 86% | **56%** |
| Q3 decompose | 71% | 61% | 90% | 64% |

Other checks: R3 vs R1 head to head is 16/15 (p=1.00) overall, but m3 is worse on rulebooks
(2/10, p=0.04) and better on Reddit (MRR 0.80 vs 0.62). Mean evidence recall@5: 69% → 80% (R1)
→ 84% (R3); context tokens@5 1516 → 1611 → 1731; Reddit share of the top 5: 29% → 32% → 35%.

### Adoption rule

| run | all p<0.05 | blind same way | no source loses >1 from top 5 | p50 < 1 s | verdict |
|---|---|---|---|---|---|
| R1 MiniLM | ✓ (0.01) | ✓ (20/10) | ✓ (top 5 entered/left: rb +7/-0, LARC +2/-0, wiki +1/-0, Reddit +3/-1) | ✓ 273 ms | **adopted** |
| R2 bge-base | ✓ | ✓ | ✗ LARC +2/-2 | ✗ 1.7 s | rejected |
| R3 bge-m3 | ✓ | ✓ | ✓ | ✗ 5.8 s, and not better than R1 (16/15) | rejected |
| R4 pool 100 | ✓ vs R0 | ✓ | — | ✓ | rejected: worse than R1 (1/8) |
| Q1–Q3 | ✗ | ✗ | ✗ (Reddit −5 / −4) | ✗ | rejected; C (transform + rerank) not run, per plan |

### Hypotheses
| # | result | verdict |
|---|---|---|
| H1 | MRR 0.58 → 0.69 (MiniLM) / 0.75 (m3); 13 questions entered the top 5 under MiniLM; p=0.01 | ✓ |
| H2 | Rulebooks gained most (+7 into top 5, 62% → 92%); Reddit +3/−1 | partly: rulebooks yes, Reddit modest (m3 does better there) |
| H3 | MiniLM *helped* LARC (+2/−0); bge-base was the one that lost 2 LARC questions | ✗ |
| H4 | Quality m3 ≥ base ≈ MiniLM, but the gaps are not significant and MiniLM is 6× / 20× faster | ✗: MiniLM is the trade-off, not bge-base |
| H5 | A pool of 100 is *worse* (1/8 vs R1): more candidates means more near-duplicates for the reranker to promote | ✓, stronger than predicted |
| H6 | Of 12 questions outside the R0 top 20: HyDE brings 3 in, multi 3, decompose 1, while the MiniLM reranker (same 50-deep pool) brings 6 | ✓ |
| H7 | HyDE invents on traps: q29 "Ma Long 4-3" (top 3 shift to Ma Long/Fan threads), q30 "37 degrees", n30 "1,000 CHF fee", n45 "right-handed", n61 "Butterfly Feint Long II". Evidence ranks barely moved, but the invented facts are what the dense side searched for | ✓ (invention confirmed) |
| H8 | Reranking *did* fix q11 (6→1), q12 (8→1), n17 (none→1), n23 (none→2); n20 stays at 4 with half its rows, n25 is still missed | ✗ mostly refuted |
| H9 | not yet measured (needs the paid answer eval) | — |

### What this says
- A small cross-encoder is the biggest retrieval gain in the lab so far: +13 points hit@5 for
  ~260 ms. It works by reading the question against the section header and body together, which
  is exactly what rulebook questions need (their wording rarely matches the rule's).
- Bigger rerankers are not reliably better here: each has a different source bias, and m3's
  5.8 s isn't justified by a non-significant gain.
- Query transforms help rulebooks (+21–26 points hit@5 for HyDE and multi) and hurt Reddit and
  LARC, where the exact words of the question (a player, a product code) are the match. Overall
  they cancel out. That is a routing idea (transform only for rule-type questions), not
  something to adopt now — and it would need its own pre-registered test.
- **Winner: R1 (MiniLM, depth 50).** Next: the paid answer eval of R0 vs R1 on dev v2 (H9),
  then test-set use #2 for R1.

## Phase 4 log — Answer eval, R0 vs R1 on dev v2 (2026-12-03, $1.23)

Same generator (gpt-4.1-mini), judge (gpt-4.1, prompt v2), 92 questions. Runs:
`results/phase4_rerank/A0-phase3`, `A1-minilm`.

| subset | n | grounded R0 | grounded R1 | up/down (p) |
|---|---|---|---|---|
| all | 92 | 82% | 88% | 12/6 (0.24) |
| blind | 62 | 83% | 89% | 9/5 (0.42) |
| v1 | 30 | 80% | 87% | 3/1 (0.62) |
| rulebook | 24 | 81% | 92% | 4/2 |
| LARC | 20 | 85% | 90% | 3/2 |
| Wikipedia | 23 | 89% | 87% | 0/1 |
| Reddit | 25 | 74% | 84% | 5/1 |

Answer score 83% → 89%; faithful 98% → 99%; tokens@5 1516 → 1611; generation p50 unchanged.

**The 18 changed questions, read by hand (not copied from the judge):**
- Two judge errors, in `hand_grades.jsonl` (approved by the user 2026-12-03): **n25** in R1 is an
  abstention ("cannot determine") graded *correct*, but the evidence was never retrieved, so it
  should be wrong. **n43**'s R0 and R1 answers say the same thing, yet R0 was graded correct and
  R1 partial; both should be partial.
  Corrected: **81.5% → 87.0% (+5.5), 11 up / 5 down, p=0.21.**
- Up (11): the questions the reranker pulled into the top 5 — q11, q12, n17, n23 (edition
  diffs and multi-row LARC), q09 and n61 (Reddit), n02 and n12 (rulebook), and three Reddit
  partials made complete.
- Down (5), all real:
  - **q13:** the reranker put "high toss serve" Reddit threads above the 16 cm rule, and the
    answer drifted into technique.
  - **n06:** the 2026 handbook chunk fell out of the top 5, so the change wasn't reported.
  - **n20:** the Tuttle Spring row fell out.
  - **n50:** the Reddit post fell out.
  - **n24:** the answer hedged on whether "Out" means short pips.

  Four of the five are evidence the cross-encoder demoted.

**H9** (+3–6 points, positive but probably not significant): **✓** +5.5 grounded points, the
same direction on blind and v1, not significant at n=92 (p=0.21). Retrieval gains are
significant; answer gains follow them but at this n can't be proven alone.

**Decision:** R1 is the Phase 4 winner (adopted on the pre-registered retrieval rule; the answer
eval agrees in direction). Next: test-set use #2 for R1 (~$0.30), once.

## Test-set use #2: R1 (Phase 4 winner) on the held-out test set (2026-12-03, $0.31)

Run once, R1 exactly as adopted (MiniLM, depth 50); nothing changed after seeing the results.
Run: `results/phase4_rerank/test-P4`. Reference: Phase 3 on the same set (`test-P3` for answers,
`test-P3-union` for retrieval on the union ruler). Only aggregate numbers and question ids were
looked at; the test questions themselves were not read.

Retrieval (40 questions with evidence):

| subset | n | hit@5 P3 → P4 | MRR P3 → P4 | ranks better/worse |
|---|---|---|---|---|
| all | 40 | 68% → 75% | 0.58 → 0.60 | 10/11 (p=1.00) |
| rulebook | 9 | 78% → 67% | 0.74 → 0.54 | 1/4 |
| LARC | 6 | 33% → 33% | 0.36 → 0.33 | 0/1 |
| Wikipedia | 12 | 83% → 92% | 0.66 → 0.78 | 4/2 |
| Reddit | 13 | 62% → 85% | 0.49 → 0.61 | 5/4 |

Answers (42; judge grades, not hand-checked — reading them would mean reading the questions):

| subset | n | grounded P3 → P4 | up/down |
|---|---|---|---|
| all | 42 | 74% → 82% | 6/3 (p=0.51) |
| rulebook | 9 | 89% → 78% | 0/1 |
| LARC | 7 | 50% → 64% | 1/0 |
| Wikipedia | 13 | 81% → 92% | 2/1 |
| Reddit | 13 | 69% → 85% | 3/1 |

Answer score 76% → 82%; faithful 98%; retrieval p50 279 ms.

### What this says
- The direction holds where it matters most: +7 hit@5 and +8 grounded points, with Reddit
  and Wikipedia gaining as on dev. None of it is significant at n=42.
- The rank-level gain did **not** replicate: 10 better / 11 worse, MRR +0.02 (dev: 27/11).
  The reranker moves evidence into the top 5 more often than not, but it also reshuffles
  questions that were already fine.
- **Rulebooks went the other way** (dev: the largest gain, 62→92%; test: 78→67%, 1/4). With
  9 questions this could be noise, but it is the same source where bge-m3 lost to MiniLM on
  dev, and q13 on dev (a rule question where Reddit threads were promoted over the rule) is
  the failure to watch. It's a candidate for Phase 5 analysis, decided on dev, not here.
- Same pattern as Phases 2–3: dev gains shrink on the blind test set. Phase 4 is still the
  best system measured on test (grounded 74% → 82%, best so far), and R1 stays adopted; the test
  set is not used to change that decision or to tune anything.

## Phase 5 — Routing, metadata filtering & observability (plan, 2026-12-03, before any code)

Roadmap revised: Phases 5–7 now build a production stack (LangGraph + Langfuse → Qdrant →
FastAPI). See `ROADMAP.md`. This section is the Phase 5 plan, pending approval.

### What dev v2 says before we build (measured on R1, free)
- **Source filtering has almost no room left at hit@5.** An oracle filter on R1's top 20
  (perfect routing, off-source chunks removed) brings **0** extra questions into the top 5.
  Filtering to the gold *document* (perfect edition extraction) also brings 0. Before
  reranking, it would have brought 2. Where filtering can still help:
  - The 8 questions whose evidence isn't in R1's top 20: q13 (rulebook); n25, n27 (LARC);
    q10, q29, n49, n50 (Reddit); n62 (Wikipedia). A filter applied *before* first-stage
    retrieval changes the candidate pool, so it may reach them.
  - Context precision: per question, R1's top 5 holds 0.38 off-source chunks for rulebook
    questions, 0.28 for Reddit and 0.43 for Wikipedia, plus 1.46 wrong-edition chunks for
    rulebook and 0.83 for LARC.
- **Rewriting rulebook queries has a small ceiling on dev.** With R1, rulebook hit@5 is
  already 92% (22/24); the only misses are q13 (>20) and n09 (rank 6). The +21–26 points seen
  in Phase 4 were measured *without* a reranker, and transform + rerank (C) was never run.
- **Traps are already handled.** Of the 7 traps (3 unanswerable, 4 false premise), R1
  answers 6 correctly and 1 as partial (q29). Faithfulness is 99%.
  - Of the 6 wrong answers to answerable questions, 4 are abstentions after a retrieval miss
    (n20, n25, n50, n62). Only 2 assert something wrong (q13, n49).
  - So the useful job of an evidence grader is to *retry retrieval* when evidence is
    missing, not to abstain more.
- **The reranker's score can't be the grader.** Median top-1 cross-encoder score:
  answerable with evidence 5.9, answerable with a miss 4.5, traps 5.0. The ranges overlap
  completely, so a score threshold is rejected before building it.
- **Routing cues are ambiguous.**
  - 9 Reddit questions mention rubbers or LARC.
  - 8 Wikipedia questions contain a year that is not an edition.
  - Only 2 of 92 questions are multi-source.
- **Metadata is already in the index.** Every chunk has `source`. Rulebook and LARC chunks
  have `edition` and `year`, and LARC rows have `group` (the supplier). Nothing needs
  re-chunking.

### Design: `phases/phase5_routing/` (imports Phases 3–4; changes nothing in them)
- `state.py`: a typed `RAGState` (TypedDict) holding question, route, filters, queries,
  candidates, retrieved, evidence grade, retry count, answer, and per-node timings and costs.
- `backend.py`: a `SearchBackend` protocol with `dense(vec, k, filter)`, `sparse(text, k,
  filter)` and `fetch(filter)`. `NumpyBackend` implements filters as boolean masks over the
  Phase 3 arrays; Phase 6 adds `QdrantBackend` behind the same interface.
- `router.py`: rules first, then an LLM.
  - Rules (deterministic, free): rulebook editions 2018–2026, LARC editions like 2018B,
    supplier names read from the index's LARC `group` values (not from eval questions).
  - LLM: gpt-4.1-mini with a JSON schema returning source ∈ {rulebook, larc, wikipedia,
    reddit, multi}, confidence and fields. Cached in sqlite like the Phase 4 transforms.
  - No dev questions are used as few-shot examples, so the router isn't fitted to the eval.
- `nodes.py`:
  - `route`
  - `rewrite` (multi-query, only when route = rulebook)
  - `retrieve_rerank` (R1, with the filter)
  - `structured_fetch` (when route = larc with a supplier and edition: all rows of that
    supplier and edition, capped by tokens)
  - `grade_evidence` (LLM: "do these chunks contain what the question asks?")
  - `generate`
  - `fallback` (an abstention with what *was* found)
- `graph.py`: a LangGraph `StateGraph` with conditional edges. `grade_evidence` may loop back
  to `retrieve_rerank` **once**, dropping the filter and adding the rewrite; then it generates
  or falls back.
- **Filter modes:** `hard` (search only the routed source and edition) and `union` (the
  filtered pool is added to the unfiltered pool and the reranker decides). `union` can't lose
  evidence to a misroute; `hard` can.
- `tracing.py`: Langfuse spans per node with latency, route, filters, top scores, tokens and
  cost (our own cost figures, passed in). It is a no-op unless Langfuse keys are set, and
  off in evals unless asked for.
  - **Default: self-hosted Langfuse in Docker.** Traces contain the questions, chunks and
    answers.
  - Langfuse Cloud would send those to a third party and needs an account you would create.
- `pipeline.py`: `Phase5Pipeline` with `.retrieve()`, `.answer()` and `.last_timing`, so
  `run_eval` and `compare` work unchanged. `run_eval` also records route, filters, retry
  count and abstention per question.
- **Tests:**
  - All nodes off → exactly R1's top 20 for 92/92 questions.
  - Router: rules, JSON parsing, cache.
  - Filter masks.
  - Graph edges and the retry bound, with a fake LLM.
  - Structured-fetch cap.
  - Tracing as a no-op.
- **New dependencies:** `langgraph`, `langfuse` (exact versions pinned at build time after
  checking their current docs), plus a `docker-compose.yml` with a `langfuse` profile.

### Experiments (dev v2; reference R1; free unless marked)
| id | what | cost |
|---|---|---|
| S0 | Graph with every node off = R1 (parity); overhead of LangGraph and of Langfuse tracing | free |
| S1 | Router accuracy vs gold source (from `sources`) and edition extraction; rules only vs rules + LLM | ~$0.02 |
| S2 | Filters: `hard` vs `union`, with the LLM router and with an oracle router (ceiling) | free |
| S3 | Rulebook-only rewrite on top of the best of S2 | ~$0.01 (cached) |
| S4 | Structured fetch for LARC supplier/edition questions (evidence recall@5 and tokens) | free |
| S5 | Evidence grader + one retry, answer eval vs A1 | ~$0.80, **paid, asked first** |
| — | Test-set use #3 for the final Phase 5 system | ~$0.35, asked first |

### Hypotheses (pre-registered)
| # | prediction | confidence |
|---|---|---|
| H1 | Router: rules + LLM label the gold source on ≥ 85/92 questions; most errors are Reddit equipment questions labelled LARC. Edition extracted exactly on ≥ 90% of questions that name one. Rules alone ≤ 75/92 | medium |
| H2 | Filters: `hard` brings ≤ 3 of the 8 out-of-pool questions into the top 5 (q13, n25 and n27 are the candidates) and loses ≥ 1 question to a misroute. `union` is never worse than R1 by more than 1 question per source. Neither is significant against R1 at hit@5 (oracle ceiling: 0 within the top 20). Off-source chunks in the top 5 fall by ≥ 50% with `hard` | medium-high |
| H3 | Rulebook-only rewrite on top of reranking changes ≤ 2 rulebook questions on dev (ceiling: q13, n09) and is not significant. Larc/Reddit are unchanged by construction. Not adopted on dev evidence; the Phase 4 transform gain was a pre-reranking effect | medium |
| H4 | Structured fetch puts *all* evidence rows in context for ≥ 2 of n20, n23, n24 (evidence recall@5 = 1) for ≤ +400 tokens on those questions. n25 ("which rubbers were added between editions") stays unfixed: it is a set difference, not retrieval (text-to-SQL, Phase 9) | medium |
| H5 | Grader + one retry recovers ≥ 2 of the 4 missed-evidence abstentions (n20, n25, n50, n62) and causes ≤ 1 new false abstention. Traps stay ≥ 6/7. Grounded score on dev +1 to +3 points, not significant. Adds ~0.6–1 s and ~$0.0005 per question | low-medium |
| H6 | Infrastructure: with every node off, the LangGraph pipeline equals R1 on 92/92 and adds ≤ 5 ms p50; Langfuse tracing adds ≤ 10 ms p50 and changes no output. The full graph's p50 retrieval latency is 0.8–1.5 s (the router's LLM call dominates), breaking the < 1 s budget unless rules alone route confidently | medium-high |

### Adoption rule (pre-registered)
- **Infrastructure** (LangGraph, Langfuse, `SearchBackend`): adopted if parity is exact (S0)
  and the overhead is within H6.
- **Quality nodes** (filter, rewrite, structured fetch, grader): each is compared with R1 on
  dev v2. A node is adopted if all of these hold:
  - ranks better ≥ worse overall;
  - the blind subset moves the same way;
  - no source loses more than 1 question from the top 5;
  - its targeted questions improve as predicted;
  - p50 latency stays < 1.5 s.

  Significance (p < 0.05) is reported but **not required** for these nodes, because their
  ceiling on dev (0–4 questions each) is below what 92 questions can prove. That is weaker
  than Phase 4's rule, and it is said here, before the results. Every adoption is labelled
  "mechanism-justified, not significant" until test-set use #3.
- **Risk of fitting to dev:** the targets (q13, n20, n25, …) were found on dev. The router,
  rules and prompts may not mention them or any eval question. The held-out test set is the
  only independent check.

## Phase 5 log — Build (2026-12-03)

Code: `src/rag_lab/phases/phase5_routing/`. Phases 3 and 4 are imported; nothing in them changed.

| file | what |
|---|---|
| `backend.py` | `SearchFilter` (sources, editions, LARC groups, chunk kinds) and the `SearchBackend` protocol: `dense` / `sparse` / `fetch`, each with an optional filter. `NumpyBackend` implements filters as boolean masks; with no filter it calls Phase 3's exact code. `hybrid()` is Phase 2's RRF against the interface. Phase 6 adds a Qdrant backend behind the same protocol |
| `router.py` | **rules:** regexes plus vocabularies read from the index (8 rulebook editions, 4 LARC editions, 166 LARC supplier groups). **llm:** gpt-4.1-mini with a JSON schema (`source`, `editions`, `supplier`). Editions are checked against the index, and a failed LLM call falls back to the rules. **oracle:** gold sources from the dev file; refuses the test set. LLM routes are cached in `data/cache/routes.sqlite`. No eval question appears in any rule or prompt |
| `graph.py` | a typed `RAGState` and two compiled LangGraph graphs. **Retrieval graph:** route → [rewrite if rulebook] → retrieve (+ filter `hard` / `union`, + LARC structured fetch) → rerank. **Answer graph:** adds grade → (sufficient → generate; else one retry: no filter, question + the grader's "missing" query, old and new pools reranked together) → generate, or fallback (generate flagged / fixed abstention). Timings and costs are summed per stage through reducers |
| `tracing.py` | a Langfuse span per node (generation spans carry model, tokens and cost). It is a no-op unless `trace=true`, the keys are set **and** an auth check passes |
| `pipeline.py` | `Phase5Pipeline.retrieve` / `.answer`, so `run_eval` and `compare` are unchanged. Route, filter, pool size, grade, retries, per-stage timing and costs go to `retrieval.jsonl` (`stages`) and `answers_run*.jsonl` (`pipeline`) |

Also:
- `Answer.info` (optional field) and `run_eval` record the pipeline facts above. The answer
  cost now includes router, rewrite and grader calls.
- `docker-compose.yml` has a `langfuse` profile: web, worker, Postgres, ClickHouse, Redis and
  MinIO, all bound to 127.0.0.1.
  - The UI is on **port 3100**, because 3000 is taken by another local project's container.
  - `docker/langfuse/init_env.py` appends local secrets and API keys to `.env` (git-ignored)
    without printing them; it has been run.
  - The containers have **not** been started yet: the images (about 3 GB) haven't been pulled.
- New dependencies: `langgraph` 1.2.25, `langfuse` 5.3.0.

**Checks:**
- **135 tests pass** (121 before + 14 new for Phase 5):
  - everything off = Phase 4 R1 (chunk ids and scores);
  - filtered search matches the masks;
  - `hybrid` = Phase 3's `HybridRetriever`;
  - rules and edition regex, including "2017 a rule" ≠ LARC 2017A;
  - LLM route checked against the index, with fallback on failure;
  - oracle router;
  - hard vs union filters;
  - rewrite only on rulebook routes;
  - structured fetch and its cap;
  - grader: exactly one retry, then fallback;
  - tracing: no-op by default, the same outputs with a fake Langfuse client, and the span
    names and token usage it records.
- **Caches no longer touched by tests:** Phase 4 and 5 tests were falling back to the real
  `data/cache` when given no cache. Now `None` means no cache and the tests use temporary
  ones. Three test entries were removed from `query_transforms.sqlite` (the 276 real Phase 4
  transforms are untouched), and `routes.sqlite`, which held only test entries, was deleted.
- **S0 parity (free):** with every node off, the graph returns R1's top 20 — ids **and**
  scores — on **92/92** dev v2 questions (`results/phase5_routing/S0-parity`).
  - Retrieval p50 282 ms vs 273 ms for R1 (rerank p50 268 ms).
  - Graph overhead (wall time minus time inside nodes): p50 **0.7 ms**, max 3 ms.
  - With `trace=true` and no Langfuse server: the same 92/92, overhead 0.6 ms
    (`S0-trace-noop`).
  - H6 so far: ✓ for parity and graph overhead. Langfuse's overhead with a live server is
    not measured yet.
- **One incident:** the first S0 run hung for 20 minutes at ~0% CPU. The same retrieval ran
  fine by hand, and the rerun with `HF_HUB_OFFLINE=1` (the models are cached) finished
  normally. The most likely cause is the model loader waiting on the Hugging Face Hub; not
  confirmed.

## Phase 5 log — Retrieval experiments S1–S4 (2026-12-04, dev v2, $0.03)

Reference R1 = `S0-parity` (identical to Phase 4 R1). Runs are in `results/phase5_routing/`.
All runs used `HF_HUB_OFFLINE=1`.

### S1 — Router accuracy (gold = the source type of the gold evidence; 2 questions are multi)
| router | correct | wrong | unrouted | editions exact* | router p50 | cost |
|---|---|---|---|---|---|---|
| rules only | 33/92 | 1 (n30) | 58 | 22/22 | 0 ms | $0 |
| LLM always (as first built) | 78/92 | 14 | 0 | 25/25 | 792 ms (wall p50 1087 ms) | $0.016 |
| **rules first, then LLM** | **79/92** | 13 | 0 | 25/25 | 718 ms | $0.010 |

\* on correctly routed rulebook/LARC questions that name an edition.

- **The code differed from the plan, and was corrected after seeing S1.** The plan said
  "rules first, then an LLM", but the first build always called the LLM and let it override
  the rules. The rules were right on 33 of the 34 questions they fired on, and the LLM
  overrode one of them wrongly (n29: LARC → multi). Rules-first matches the pre-registered
  design and skips the LLM call on 37% of questions. It is still a change made after seeing
  dev results, so it is recorded here.
- **Errors:**
  - 7 Reddit questions routed to Wikipedia (q10, q23, q24, q29, n46, n56, n58). Community
    questions about players and history read like encyclopedia questions.
  - 2 Wikipedia questions routed to rulebook (n32, n44: tournament formats).
  - 1 Reddit question routed to LARC (q20).
  - 1 rulebook question routed to Wikipedia (n16).
  - 2 multi-source questions (n30, n62).

### S2 — Metadata filters (rules-first LLM router; oracle = perfect routing, a ceiling)
| run | hit@5 | MRR | ranks vs R1 (all) | blind | top 5 entered/left (rb, LARC, wiki, Reddit) | off-source slots/q in top 5 (rb, LARC, wiki, Reddit) | wrong-edition slots/q (rb, LARC) |
|---|---|---|---|---|---|---|---|
| R1 | 86% | 0.69 | — | — | — | 0.38, 0.22, 0.43, 0.28 | 1.46, 0.83 |
| oracle + hard | 86% | 0.72 | 8/2 (p=0.11) | 6/2 | +1/−1, 0, 0, 0 | 0, 0, 0, 0 | 0, 0 |
| oracle + union | 84% | 0.69 | 0/3 (p=0.25) | 0/3 | +0/−2, 0, 0, 0 | 0.38, 0.17, 0.43, 0.24 | 1.42, 0.78 |
| LLM + hard | 78% | 0.64 | 9/11 (p=0.82) | 7/8 | +2/−1, 0, +0/−2, **+0/−6** | 0.21, 0, 0.48, **1.60** | 0.17, 0.56 |
| LLM + union | 86% | 0.69 | 0/4 (p=0.12) | 0/4 | 0, 0, 0, 0 | 0.38, 0.17, 0.43, 0.28 | 1.46, 0.83 |

- **Perfect routing would help, modestly:** q13 goes from outside the top 20 to rank 1,
  n06 from 5 to 1, q03 from 3 to 2, and the top 5 holds no off-source or wrong-edition
  chunks. It is still not significant (8/2).
- **The real router cancels the benefit:**
  - Each Reddit question routed to Wikipedia searches the wrong source entirely: 6 Reddit
    questions lose their evidence from the top 5, and Reddit questions end up with 1.6
    off-source chunks in their top 5.
  - `hard` can't absorb router errors; `union` absorbs them but changes nothing.
- None of the Reddit or Wikipedia misses beyond the top 20 (q10, q29, n49, n50, n62) is fixed
  even by perfect routing. Their evidence isn't reachable by the first-stage search in its
  own source either.

### S3 — Rewrite rulebook-routed questions (multi-query, on R1)
25 questions were rewritten. Ranks: 1 better / 2 worse (rulebook +1/−2 in the top 5); n09
moved 6 → 5. Each rewrite adds ~1.6 s (query transform p50 1629 ms). No gain.

### S4 — LARC structured fetch (whole supplier list for the routed edition, cap 40 rows)
New rows reached the reranker for **1** question (n26: 13 rows); nothing changed in the top 5;
evidence recall@5 is unchanged on n20, n23, n24 and n25.
- **n20:** all 16 Tuttle 2017A rows were *already* in the 50-candidate pool. The reranker
  ranks the Spring row below 5, so this is a ranking problem, not a recall one.
- **n23, n24, n25:** Donic, TSP and Xiom have more than 40 rows in those editions, so nothing
  was fetched (by design, to bound tokens).

### Hypotheses
| # | result | verdict |
|---|---|---|
| H1 | 79/92 (predicted ≥ 85). Most errors are Reddit→Wikipedia (7), not Reddit→LARC (1). Editions exact on 25/25; rules alone 33/92 (≤ 75 ✓) | ✗ on accuracy, ✓ on editions |
| H2 | `hard` brought 1 of the 8 out-of-pool questions in (q13; ≤ 3 ✓) and lost questions to misroutes (6 Reddit; ✓). Not significant ✓. Off-source slots fell ≥ 50% only with perfect routing; with the real router they rose on Reddit. `union` with perfect routing lost 2 rulebook questions (> 1 ✗) | mostly ✓; the router, not the filter, is the limit |
| H3 | 1/2, not significant, not adopted | ✓ |
| H4 | 0 of n20, n23, n24 got all their evidence; fetch fired once | ✗ — the miss is ranking (n20) or supplier size (n23–n25) |
| H6 (latency) | rules-first LLM router p50 718 ms → retrieval ≈ 1.0 s with the router (1.09 s when the LLM always ran) | ✓ (inside 0.8–1.5 s; over the 1 s budget) |

### Adoption (pre-registered rule)
- **Infrastructure** (LangGraph graph, `SearchBackend`, tracing hooks): **adopted**. Parity is
  exact and the overhead is 0.7 ms.
- **Filters, rewrite, structured fetch: not adopted.** LLM + hard is worse (9/11; Reddit
  −6), LLM + union is worse in direction (0/4), rewrite is worse (1/2), and fetch has no
  effect. The router stays in the graph and records its decision in every trace, but no
  quality node uses it yet.
- **Retrieval after S1–S4 is still exactly R1**, now running through the graph.
- **Still to run: S5** (evidence grader + one retry, paid, ~$0.80). Its target is the 4
  abstentions after missed evidence, and it doesn't depend on the router.

### What this says
- Routing helps only as much as the router is right. A wrong hard filter costs more than a
  right one gains: one misroute removes the whole correct source, while a correct route only
  removes noise the reranker was already mostly ignoring.
- At this corpus size, the cross-encoder already does most of what metadata filtering would
  do. Filtering pays for itself only with near-perfect routing, or as a precision tool where
  the cue is explicit.
- **Idea not tested, and it would be post-hoc:** apply the hard filter only when the
  deterministic rules fire (33/34 precise: explicit "LARC 2018B" or "Handbook 2025" cues), and
  never on the LLM's guesses. It is principled, but it was conceived after seeing S1–S2, so it
  needs its own pre-registration and the test set to count.

## Phase 5 log — S5: evidence grader + one retry, answer eval (2026-12-04, $0.72)

Run: `results/phase5_routing/S5-grader-retry`. Retrieval = R1 (no router, no filter);
grader = gpt-4.1-mini; fallback = generate (flagged). Reference: A1 (Phase 4 R1 answers,
with the approved hand grades). S5's grades are the judge's; the 10 questions that changed
were read by hand and the grades agree.

| | A1 (R1) | S5 |
|---|---|---|
| grounded score | 87.0% | **84.8%** |
| answer score | 89% (judge) | 86% |
| faithful | 99% | 98% |
| traps correct | 6/7 + q29 partial | 6/7 + q29 partial |
| better / worse vs A1 | — | 2 / 4 (p=0.69) |
| retries | — | **31 of 92** (first grade: partial on most; final grades 63 sufficient / 22 partial / 7 insufficient) |
| added cost / latency | — | $0.095 (13% of the run); grader p50 0.85 s, plus a retry on a third of questions |

**Changes, split by cause:**
- **The context changed (the grader's doing) on 8 questions: 1 better, 3 worse.**
  - **n62 better** (wrong → partial): the retry query found the Paris 2024 gold. The only one
    of the 4 target abstentions recovered.
  - **n02 worse** (correct → wrong): A1's top 5 had the Athletes' Commission composition.
    The grader called it "insufficient", and the retry's new candidates (Executive
    Committee, Council) outranked it in the reranked pool. A false abstention *created* by
    the grader.
  - **n43 worse** (partial → wrong): after the retry the answer no longer names the winner.
  - **n09 worse** (correct → partial): the retry pulled youth-championship rules over the
    general eligibility rule.
  - q30, n30, n38, n61: different context, same grade.
- **The context was unchanged on 84 questions:** 1 better (n24), 1 worse (q03). This is
  generation noise. Only 39 of the 92 answer texts are identical to A1's, even at
  temperature 0 with a seed.
- **The targets:** n20, n25 and n50 were retried and stayed wrong. q13, the confident wrong
  answer, was graded "sufficient", so the grader can't see a topically related but wrong
  context.

**H5:** ≥ 2 of the 4 missed-evidence abstentions recovered → **1 (n62) ✗**; ≤ 1 new false
abstention → **2 (n02, n43) ✗**; traps ≥ 6/7 → ✓; grounded +1 to +3 → **−2.2 ✗**. **Not adopted.**

**Why it failed:**
- **The grader is too strict.** It sees five chunks and asks for all of the answer, so it
  says "partial" on about a third of answerable questions; a retry for each is expensive
  and risky.
- **A retry makes the pool bigger, not better.** The old and new candidates are reranked
  together, and as with R4 (pool of 100), a bigger pool gives the cross-encoder more
  plausible-but-wrong chunks to promote. Retrying without verifying that the new context is
  better can only shuffle.
- **The grader shares the reranker's blind spot.** It judges topical relevance, so q13's
  "high toss" threads look sufficient.

## Phase 5 — Decision (2026-12-04)
- **Adopted:**
  - the LangGraph pipeline, the `SearchBackend` interface, the rules-first router (recorded
    in every trace, used by no quality node), and Langfuse tracing hooks;
  - exact parity with R1 and 0.7 ms of graph overhead.
- **Not adopted:**
  - metadata filters (S2);
  - rulebook rewrite (S3);
  - LARC structured fetch (S4);
  - evidence grader + retry (S5).

  Each was measured against R1 on dev v2 under the pre-registered rule, and none improved
  on it.
- **The Phase 5 system answers exactly like R1.** Test-set use #3 would re-measure R1
  (already done in use #2), so **it is skipped**: the held-out set is kept for a phase that
  changes the system.
- **What Phase 5 taught:**
  - A component that can *remove* the right evidence — a wrong hard filter, a too-strict
    grader that triggers a retry — has a cost the reranker can't undo. Every gate needs to be
    measured for its false positives first.
  - At this corpus size, the cross-encoder already captures most of what routing would add.
- **Candidate experiments, written after seeing results (each needs its own
  pre-registration):**
  - a hard filter only when the deterministic rules fire;
  - a retry that is kept only if a second grade improves;
  - a generator prompt that lists *every* matching row (n20).

## Tracing setup change (2026-12-04)
rag_lab no longer runs its own Langfuse stack (the user already runs a self-hosted Langfuse in
Docker at `http://localhost:3000`):
- **Removed:** the six Langfuse services from `docker-compose.yml` (now an empty shell for
  Phase 6's Qdrant), `docker/langfuse/init_env.py`, and the 11 generated `LANGFUSE_*` values
  in `.env`.
- **Added:** `.env` has `LANGFUSE_BASE_URL=http://localhost:3000`.
- **Still to do:** create a `rag-lab` project in that Langfuse, generate an API key pair, and
  add `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` to `.env` (steps in `tracing.py`). Until
  then `trace=true` is a no-op.

## Live tracing check (2026-12-04, free)
- **Langfuse connection:** the user's self-hosted Langfuse at `localhost:3000`, project
  `rag-lab`. The auth check passed. One manual trace was read back through the API: 4 spans
  (root, `rag_retrieve`, `route`, `retrieve`), and the `retrieve` span holds the top chunks
  and rerank scores. All 94 traces from the benchmark arrived (92 questions + warm-up +
  the manual check).
- **Overhead:** three retrieval runs back to back on dev v2, tracing off / on / off
  (`results/phase5_routing/B1`–`B3`):

| run | top 20 = R1 | p50 latency | p95 | latency minus rerank, p50 | graph overhead p50 |
|---|---|---|---|---|---|
| off (B1) | 92/92 | 279 ms | 329 ms | 12.2 ms | 0.6 ms |
| **on (B2)** | 92/92 | 281 ms | 335 ms | **12.4 ms** | 0.7 ms |
| off (B3) | 92/92 | 287 ms | 349 ms | 12.2 ms | 0.7 ms |

  Tracing costs about **0.2 ms per question** (3 spans; exported in the background). That is
  smaller than the 8 ms drift between the two "off" runs, and outputs are identical. H6
  (Langfuse overhead ≤ 10 ms, no output change): **✓**.

## Phase 6 — Production search backend: Qdrant in Docker (plan, 2026-12-04, before any code; approved)

### Goal
Move first-stage search out of Python memory into a containerized Qdrant, behind Phase 5's
`SearchBackend` interface. Change nothing the user sees: the reranker, the generator and the
graph stay as they are. Then measure what a real vector database adds and costs at this corpus
size: approximate (HNSW) search, server-side fusion, quantization, filtered search and
incremental updates. **No LLM calls: everything in this phase is free.**

### What we're moving (measured)
- 81,164 chunks:
  - dense: 384-dim float32, unit-normalised, so dot product = cosine (125 MB);
  - BM25: float32 weights already holding `idf · saturated tf`, 9.43M nonzeros over 143,854
    terms.
- Filter fields: `source`, `edition`, `group` (LARC supplier), `kind`.
- Ports 6333 (HTTP) and 6334 (gRPC) are free on this machine.

### Design: `phases/phase6_qdrant/` (imports Phase 5; changes nothing in it)
- **`docker-compose.yml`:** one `qdrant` service. The image tag is pinned at build time,
  must be ≥ v1.16 (needed for RRF with an explicit k), and is checked against the current
  release. It binds to `127.0.0.1:6333/6334` and keeps its data in a named volume.
  Pulling the image is a download (roughly 200 MB, to confirm) and needs your OK.
- **`indexer.py`:** builds collection `rag_lab_p3` from the Phase 3 index files (no
  re-chunking or re-embedding).
  - One point per chunk; the point id is the chunk's row number, so results map back exactly.
  - Named vector `dense` (384, **DOT**, not cosine, to match NumPy exactly).
  - Sparse vector `bm25`: the stored weights for that chunk's row, **no IDF modifier** (IDF is
    already baked in).
  - Payload: chunk id, doc id, title, text, header, source, edition, group, kind, with
    keyword payload indexes on the four filter fields.
  - Records build time, points, disk size and the container's memory.
- **`backend.py`:** `QdrantBackend` implementing `dense` / `sparse` / `fetch`.
  - `SearchFilter` is translated to a Qdrant `Filter`. Editions become "edition in {…} OR
    no edition", the same rule as the NumPy mask.
  - A sparse query is the query's BM25 term ids with weight 1.0 each, so the dot product
    *is* our BM25 score.
  - `fetch` is a filtered `scroll` in id order.
  - Options:
    - `search=exact|hnsw` (`hnsw_ef`);
    - `fusion=client|server` (server: one `query_points` call with a dense and a sparse
      prefetch of 50 each and `RrfQuery(k=60)`);
    - `quantization=none|int8` (scalar, with rescoring);
    - `bm25=baked|idf_modifier` (store only the saturated tf and let Qdrant compute IDF,
      which is the variant that stays correct under updates).
- **`config.py`:** `Phase6Config(Phase5Config)` with `backend=numpy|qdrant` plus the options
  above. Defaults: Qdrant, exact, client-side fusion, no quantization, baked BM25. That is the
  parity configuration.
- **Tests (no Docker):** `qdrant-client`'s in-memory local mode does exact search.
  - The Qdrant backend matches `NumpyBackend` on the tiny test corpus: dense, sparse, every
    filter combination, and fetch.
  - Filter translation units.
  - Server-side fusion against our `rrf()`.
  - The indexer is idempotent: re-running it doesn't duplicate points.
- `pipeline.py` falls back to `NumpyBackend` with a clear message if Qdrant is unreachable.

### Experiments (dev v2; reference R1 = Phase 5 with every node off; all free)
| id | what |
|---|---|
| Q0 | Parity: Qdrant exact + client-side fusion vs R1. Top-20 ids and scores on 92 questions; latency per stage |
| Q1 | HNSW (m=16, ef_construct=100; hnsw_ef 64 / 128 / 256): dense top-50 recall vs exact, end-to-end metrics, latency |
| Q2 | Server-side RRF (k=60) vs client-side: top-20 agreement, latency |
| Q3 | int8 scalar quantization (with rescoring): container memory, top-50 recall, metrics |
| Q4 | Filtered search: S2's oracle filters, Qdrant vs NumPy masks (exact and HNSW), plus latency on small subsets (one LARC edition ≈ 1–1.5k rows) |
| Q5 | Updates: `bm25=idf_modifier` vs baked (parity), and add / delete one document without a rebuild (searchable at once?) |

### Hypotheses (pre-registered)
| # | prediction | confidence |
|---|---|---|
| H1 | Q0: exact Qdrant + client-side RRF reproduces R1's top 20 on ≥ 91/92 questions. Any difference comes from float32 summation order breaking near-ties; hit@5 and MRR are identical | high |
| H2 | Q1: HNSW with hnsw_ef=128 gives ≥ 0.99 mean dense top-50 recall vs exact and changes the reranked top 5 on ≤ 2 questions; no significant metric change. ef=64 loses measurably more | medium-high |
| H3 | Q0/Q2 latency: Qdrant first stage (two queries over local HTTP) p50 is 15–40 ms vs NumPy's ~11 ms, so **slower** at this size. End-to-end p50 rises ≤ 10%, because the reranker (~270 ms) dominates. Server-side fusion (one round trip) cuts first-stage time by ≥ 30% and matches client-side top 20 on ≥ 88/92 (ties broken differently) | medium |
| H4 | Q3: int8 quantization cuts the dense vectors' memory about 4× (≈ 125 → ≈ 32 MB), with top-50 recall ≥ 0.98 after rescoring and no metric change. At 81k chunks it's unnecessary; it's a lesson for 10× the size, not something to adopt | medium |
| H5 | Q4: exact filtered search equals the NumPy masks on 92/92. With HNSW and payload indexes, filtered top-50 recall stays ≥ 0.98 even for one LARC edition, because Qdrant switches to a payload-index scan when a filter is very selective | medium |
| H6 | Q5: the IDF-modifier variant matches baked BM25 on ≥ 88/92 top-20 lists (Qdrant's IDF formula is the same Lucene form; `avgdl` stays fixed at build time). A new document is searchable right after upsert with no rebuild, while baked IDF is only exact after a full reindex | medium-low |

### Adoption rule (pre-registered; infrastructure tier, as in Phase 5)
- **The Qdrant backend replaces NumPy** if H1 holds (≥ 91/92 identical top 20, no metric
  change) **and** end-to-end p50 retrieval latency rises ≤ 10%.
- **A variant** (HNSW, server-side fusion, int8, IDF modifier) is adopted if all of these hold:
  - ranks vs the exact Qdrant run are not worse (better ≥ worse);
  - no source loses more than 1 question from the top 5;
  - it delivers its stated operational benefit (latency, memory or updatability).
- **No paid answer eval and no test-set use**, unless an adopted variant changes the top 5 on
  more than 2 dev questions. Then one answer eval on dev, asked for first.

### Risks
- Float ties: our NumPy argpartition and Qdrant may order equal scores differently. Q0 reports
  every mismatch with its score gap.
- Qdrant's default RRF k is 2, not 60: set explicitly (needs ≥ v1.16).
- Qdrant `COSINE` re-normalises vectors; `DOT` is used for exact parity.
- Docker on macOS runs a Linux VM, so latencies include the VM network hop. They are
  reported as "this machine", not as a production number.

## Phase 6 log — Build and experiments Q0–Q5 (2026-12-04, dev v2, free)

### Build
- **Qdrant:** `qdrant/qdrant:v1.20.3` (295 MB image, more than the ~200 MB estimate), pinned in
  `docker-compose.yml`. Bound to 127.0.0.1, telemetry off, named volume, healthcheck through
  bash's `/dev/tcp` (the image has no curl or wget). `qdrant-client` 1.20.0.
- **`phases/phase6_qdrant/`:**
  - `config.py`: `Phase6Config(Phase5Config)`, defaults to the parity configuration.
  - `indexer.py`: Phase 3 index → collection, idempotent (fixed ids, completeness check).
  - `backend.py`: `QdrantBackend` with `dense` / `sparse` / `fetch` and server-side `hybrid`.
  - `pipeline.py`: Phase 5's graph; falls back to NumPy if Qdrant is unreachable or the
    collection is incomplete.
  - `bench.py`: first-stage measurements for Q0–Q5 → `results/phase6_qdrant/bench/`.
- **Tests:** 12 new, no Docker (qdrant-client's in-memory mode). 147 tests pass.
- **Indexing:** 80,341 points (the R1 variant `wk_windows`; R1 was always 80,341, not 81,164
  as I wrote in a summary). Upload 33 s, optimise 2 s, 5 segments.
  - On disk: 398 MB = dense 118 + payload 109 + BM25 vectors 60 + BM25 inverted index 59 +
    payload indexes 9 + HNSW links 2.
  - Container RAM with one collection: ~380 MB at rest.
- **Found while testing — Qdrant's RRF counts ranks from 0:** score = 1/(k + rank₀), while
  Phase 2's `rrf()` uses 1/(k + rank₁). Checked on both the server and local mode. So the
  server-side query uses `Rrf(k = rrf_k + 1)`, which gives our formula to the last bit. Without
  this, "k=60" on the server would silently be our k=59.
- **Collections:**
  - `rag_lab_p3`: baked BM25, float32.
  - `rag_lab_p3_int8`: Q3.
  - `rag_lab_p3_idf`: Q5.
  - `rag_lab_p3_m32`: exploratory, see Q1.

### Q0 — Parity: exact Qdrant + client-side RRF vs R1
| | top-20 identical (ids) | top-5 identical | hit@5 / MRR | ranks better/worse | first stage (`retrieve_s`, incl. query embedding) p50 | end-to-end p50 |
|---|---|---|---|---|---|---|
| R1 (S0-parity) | — | — | 86% / 0.69 | — | 11.5 ms | 282 ms |
| NumPy via Phase 6 (2 runs) | 92/92 | 92/92 | 86% / 0.69 | 0/0 | 11.3 / 11.1 ms | 276 / 280 ms |
| **Qdrant exact (2 runs)** | **84/92** | **92/92** | 86% / 0.69 | 0/0 | 21.1 / 20.4 ms | 291 / 286 ms |

What differs, by retriever (`bench parity`, top 50, before reranking):
- **Dense:** identical on 92/92 (same order, max score difference 1.5e-7).
- **BM25:** same order on 38/92 and same set on 77/92. Every disagreement is a near-tie
  (|Δ| ≤ 1e-5): float32 sums in another order, then ties broken differently at the 50 cut.
  - Such ties are common here. The same LARC row or rulebook section in several editions has
    near-identical term weights.
  - The 8 changed top-20 lists differ from rank 6 to 19, in LARC/rulebook rows of other
    editions and one Wikipedia lead.
- **Latency per call:**

  | | NumPy | Qdrant over HTTP |
  |---|---|---|
  | dense | 2.5 ms | 4.6 ms |
  | sparse | 0.8 ms | 2.2 ms |

  The ~+3.5 ms per query pair is the Docker VM round trip plus serialisation.

### Q1 — HNSW (m=16, ef_construct=100) vs exact, dense top-50 recall (`bench hnsw`)
| hnsw_ef | mean recall@50 | min | questions < 1 | top-10 changed | dense p50 | e2e: top-20 identical / top-5 changed / ranks better–worse |
|---|---|---|---|---|---|---|
| exact | 1 | 1 | 0 | 0 | 4.4 ms | — |
| 64 | 0.902 | 0.34 | 63 | 27 | 1.6–2.7 ms | 63/92 · 5 · 1/1 |
| 128 | 0.955 | 0.44 | 46 | 18 | 2.2–2.5 ms | 77/92 · 2 · 0/2 (p=0.50) |
| 256 | 0.976 | 0.46 | 33 | 12 | 2.1–2.6 ms | 84/92 · 0 · 0/0 |
| 512 | 0.988 | 0.76 | 21 | 7 | 2.9 ms | — |

- **Recall is much worse than typical** (≥ 0.99 at ef=128 is common at this size). Equal scores
  don't explain it: a tie-aware recall, where any result scoring at least the exact 50th
  counts, gives the same numbers.
- Exact duplicate vectors don't explain it either: only 174 of 80,341 have one.
- **The misses are near-duplicates:** n21 misses 25 LARC rows, q14 and n14 rulebook sections,
  n33 Wikipedia. These are the same row or section in 10–30 editions, differing only in the
  header. Dense clusters of near-copies fill each other's neighbour lists, which hurts how the
  graph is traversed.
- **Exploratory check (not pre-registered):** `m=32, ef_construct=256`.

  | hnsw_ef | mean recall@50 | min |
  |---|---|---|
  | 128 | 0.981 | 0.76 |
  | 256 | 0.992 | 0.88 |
  | 512 | 0.996 | 0.94 |

  A denser graph helps but is still not lossless.

### Q2 — Server-side RRF (one request) vs client-side (two requests + `rrf()`)
| | client p50 / p95 | server p50 / p95 | change |
|---|---|---|---|
| HTTP | 6.1 / 8.8 ms | 4.6 / 8.5 ms | −26% |
| gRPC | 4.7 / 5.9 ms | 3.5 / 4.4 ms | −27% |

- **Before reranking:** same top-20 order on 28/92 and same top-50 set on 73/92. Scores agree
  to 3e-9.
  - Every difference is an exact RRF tie: a chunk at rank r in dense only scores exactly the
    same as one at rank r in BM25 only. Qdrant orders those differently.
- **End to end:**
  - top-20 identical 87/92; top 5 identical 92/92; 0/0 ranks;
  - `retrieve_s` 17.3 vs 21.1 ms (−18%, including the embedding).

### Q3 — int8 scalar quantization (quantile 0.99, `always_ram`, rescoring)
- **Size:** the quantized copy is **29 MB vs 118 MB** of float32 (4.1×). But the originals are
  kept for rescoring, so on disk the collection grows 398 → 426 MB. RAM only falls if the
  originals move to disk (`on_disk=true`), which wasn't tested.
- **Recall vs exact:**

  | search | mean recall@50 | dense p50 |
  |---|---|---|
  | HNSW ef=128, int8 | 0.950 | 5.0 ms |
  | HNSW ef=128, int8, oversampling 2 | 0.950 | 3.2 ms |
  | HNSW ef=128, float32 | 0.955 | 2.2 ms |
  | exact + int8 + rescore | 1.000 | 4.1 ms |

  Almost all the loss is HNSW's, not int8's.
- **End to end:** top 5 changed on 2 questions; ranks 0/1; slower (`retrieve_s` 23.7 ms).

### Q4 — Filtered search, S2's oracle filters (90 filtered questions)
| | dense same order as the NumPy mask | BM25 same order | dense mean recall@50 (min) | one LARC edition (41–1,566 rows): recall | p50 Qdrant / NumPy |
|---|---|---|---|---|---|
| exact | **90/90** | 51/90 (near-ties, as in Q0) | 1.000 (1.00) | 1.000 | 2.2 / 2.1 ms |
| HNSW ef=128 | 71/90 | 51/90 | 0.984 (0.78) | **1.000** | 1.9 / 1.9 ms |

For very selective filters, Qdrant's planner switches from the graph to a payload-index scan,
so a single LARC edition is searched exactly even in HNSW mode.

### Q5 — Updates: `bm25=idf_modifier` vs baked
- **Same formula:** scores agree to 1e-5 (float32).
  - BM25 top 50: same order on 42/92 and same set on 75/92, with every disagreement a near-tie.
  - Fused top 20: 53/92.
  - End to end: top-20 identical 83/92, top 5 changed on 1 (q07: a non-gold Wikipedia chunk at
    rank 4 left the 50-candidate pool at a tie; gold still at rank 1), ranks 0/0.
- **Live update** (one made-up document with a new term, upserted into `rag_lab_p3_idf`):
  - Upsert took 8 ms and the document was found by the new term and by its vector at once.
  - Its score was 20.507418 against my hand computation of 20.507417. That hand computation
    uses N+1 documents, so Qdrant's IDF already counted the new point.
  - Delete took 12 ms; the document was gone immediately and the count was back to 80,341.
  - With baked weights, every other chunk's IDF would stay stale until a full re-index.

### Combined (the variants that pass the variant rule, together)
| run | top-5 changed vs exact | ranks | hit@5 / MRR | `retrieve_s` p50 | e2e p50 |
|---|---|---|---|---|---|
| C1: server fusion + idf_modifier, exact | 1 (q07) | 0/0 | 86% / 0.69 | 18.4 ms | 277 ms |
| C2: C1 + HNSW ef=256 | 1 (q07) | 0/0 | 86% / 0.69 | 15.1 ms | 279 ms |

### Hypotheses
| # | prediction | result |
|---|---|---|
| H1 | ≥ 91/92 identical top 20, differences from float ties, metrics identical | **Failed as written: 84/92.** The mechanism was right (dense exact; every BM25 disagreement a near-tie ≤ 1e-5) but I underestimated how often it happens: near-duplicate chunks across editions tie often. Top 5 identical 92/92, metrics identical, 0/0 ranks |
| H2 | ef=128: recall ≥ 0.99, top 5 changed ≤ 2, no metric change; ef=64 worse | **Recall failed (0.955).** Top 5 changed exactly 2 (holds), ranks 0/2 p=0.50 (no significant change), ef=64 worse (holds). Cause: near-duplicate clusters; m=32 helps |
| H3 | Qdrant slower (15–40 ms first stage vs ~11); e2e +≤ 10%; server fusion −≥ 30% and ≥ 88/92 top-20 agreement | **Mostly held.** Slower: +9–10 ms per query (21 vs 11 ms). E2E +3–5% (286–291 vs 276–280 ms). Server fusion −26/27%: **missed 30%**. Agreement 87/92: **missed 88 by one**, and every difference is a tie |
| H4 | int8 cuts dense memory ~4×, recall ≥ 0.98, no metric change, don't adopt | **Partly.** The quantized copy is 4.1× smaller, but with originals kept for rescoring nothing is saved. Recall 0.950 (fails) but that's HNSW's loss; int8 itself costs 0.005. No metric change; not adopted (as predicted) |
| H5 | Exact filtered = masks; HNSW filtered recall ≥ 0.98 even for one LARC edition | **Held** for dense: 90/90 identical; HNSW 0.984 mean, 1.000 on single editions. BM25 differs only by Q0's near-ties |
| H6 | IDF modifier ≈ baked (≥ 88/92 top 20); new doc searchable at once | **Formula and updates held** (scores agree to 1e-5; live IDF verified to 6 digits). **List agreement failed:** 83/92 top-20 identical, from the same near-ties |

### Adoption (pre-registered rule, applied as written)
- **Qdrant replaces NumPy:** needs H1 (≥ 91/92 identical top 20) **and** e2e p50 +≤ 10%.
  Latency passes (+3–5%). **H1 fails (84/92), so by the rule as written, Qdrant does not
  replace NumPy.**
  - What the 8 differences are: chunks with near-equal BM25 scores ranked differently. They
    show up at ranks 6–19 and never reach the top 5, which the generator reads.
  - Proposed amendment, **post-hoc and so only on your approval:** define parity as
    "dense identical, every sparse disagreement a near-tie (|Δ| ≤ 1e-5), top 5 identical,
    metrics identical". Q0 meets that on 92/92.
  - Without the amendment, NumPy stays the reference and Qdrant stays an option.
- **Variants** (each against exact Qdrant: better ≥ worse, no source −>1 in the top 5, delivers
  its benefit):

  | variant | ranks | top 5 changed | benefit | rule |
  |---|---|---|---|---|
  | HNSW ef=64 | 1/1 | 5 | ~2 ms per query | passes on the letter; fails the "> 2 top-5 changes" eval trigger |
  | HNSW ef=128 | 0/2 | 2 | ~3 ms | **fails** (better < worse) |
  | HNSW ef=256 | 0/0 | 0 | −4.5 ms `retrieve_s` | passes |
  | server fusion | 0/0 | 0 | −18% `retrieve_s`, one round trip | **passes** |
  | int8 | 0/1 | 2 | none as configured | **fails** |
  | idf_modifier | 0/0 | 1 | live IDF under upserts/deletes | **passes** |

- **Recommendation:**
  - Adopt **server fusion + idf_modifier on exact search (C1)** as the Phase 7 serving
    configuration.
  - Keep HNSW off at this size. ef=256 passes, but it saves 3–4 ms of ~280 and its recall loss
    falls on exactly the small sources (LARC, rulebook, Wikipedia) that R1 is good at.
  - Revisit HNSW with `m=32, ef_construct=256` past ~1M chunks, where exact search stops being
    a few milliseconds.
- **No paid answer eval and no test-set use:** no candidate changes the top 5 on more than 2
  dev questions (C1: 1).

### What this says
1. **Exact search is a viable default at this size.** 4 ms for 80k × 384 dimensions.
2. **"Identical results" is a stronger claim than "same quality".** Ranked retrieval over
   near-duplicate documents has many ties, and any two engines break ties differently. The
   parity test that holds up checks quality metrics plus the top k the generator reads, and
   explains every remaining difference.
3. **The surprises came from the data, not from Qdrant.** Edition-repeated content made HNSW
   worse than usual. Qdrant's 0-based RRF ranks would have silently changed k.
4. **Quantization only saves memory if the originals leave RAM.** Rescoring needs them
   somewhere.

## Phase 6 — Decision (2026-12-04, approved)
1. **Parity amendment accepted (post-hoc, flagged as such).** Backend parity now means four
   things:
   - dense results identical;
   - every BM25 disagreement a near-tie (|Δ| ≤ 1e-5);
   - top 5 identical;
   - metrics identical.

   Q0 meets this on 92/92, so **Qdrant replaces NumPy** as the serving backend. NumPy stays
   the fallback and the R1 reference.
2. **C1 is the `Phase6Config` default:** exact search, server-side RRF (k + 1 for Qdrant's
   0-based ranks), Qdrant's IDF modifier (collection `rag_lab_p3_idf`).
   - Off at 80k chunks: HNSW (exact search takes ~4 ms) and int8 (no RAM saving while the
     originals stay in RAM).
   - The Q0 parity configuration remains `--set fusion=client --set bm25=baked`, and `bench.py`
     measures against it.
3. **Confirmation run `P6-default`:**
   - top 20 identical to C1 on 91/92 (one tie reordered between runs: server-side ties aren't
     ordered deterministically);
   - top 5 vs R1 changed only on q07 (non-gold, gold still rank 1);
   - hit@5 76/92 vs R1 76/92; e2e p50 291 ms.
4. **No paid answer eval and no test-set use #3:** the top 5 changes on 1 dev question (≤ 2).
5. **Phase 6 closed.**
   - Collections left in Qdrant: `rag_lab_p3_idf` (default), plus `rag_lab_p3`,
     `rag_lab_p3_int8` and `rag_lab_p3_m32` (experiments; they can be dropped).
   - New tests: 13; suite 148 passed.

## Phase 7 — Production API + portfolio README (plan, 2026-12-04, before any code; approved, D1 skipped)

### Goal
Serve the adopted system (R1 reranking + Phase 5 graph + Phase 6 C1 on Qdrant) over HTTP, then
document the whole project as a portfolio README. The README's numbers are generated from
`results/`, never typed by hand. Nothing about retrieval or generation changes: the API must
return what `run_eval` returns.

### Design: `phases/phase7_api/` (imports Phase 6; changes nothing in it)
- **`schemas.py`** (pydantic v2):
  - `AskRequest`:
    - `question`: 3–1,000 characters;
    - `top_k`: 1–10, default 5;
    - `include_context`: whether to return chunk text.
  - `AskResponse`:
    - `answer`;
    - `citations` [n, chunk_id, doc_id, source, title, header, edition, rerank score], with the
      [S1]… markers in the answer mapped to them;
    - `route`, `filters`;
    - `latency_ms` per stage (embed+search, rerank, generate, total);
    - `cost_usd`, `trace_id`, `backend`, `request_id`.
  - `HealthResponse`.
- **`service.py`:** builds `Phase6Pipeline` once at startup (FastAPI lifespan).
  - Warm-up: one search through both models, so the first user request isn't a cold start.
  - Records how long startup took.
  - Uses `answer()` only: thread-safe, metrics in `Answer.info`. It never uses `retrieve()`,
    whose `last_timing` isn't thread-safe.
- **`app.py`:**
  - **`POST /ask`:** full answer (paid: one gpt-4.1-mini call, ~$0.002).
  - **`POST /search`:** retrieval + rerank only, free. Used for the parity, latency and load
    tests and for debugging.
  - **`GET /health`:**
    - liveness, plus readiness: models loaded, Qdrant reachable, point count = index;
    - which backend is serving (`qdrant` or the NumPy fallback);
    - config, git sha;
    - status codes: 200 ok, 200 degraded (fallback), 503 not ready.
- **Concurrency:** the pipeline is synchronous and CPU-bound (torch), so requests run in a
  thread pool.
  - An `asyncio.Semaphore` caps concurrent pipeline runs (`MAX_CONCURRENCY`, default 2, set by
    the A2 measurement).
  - A request that waits longer than `QUEUE_TIMEOUT_S` gets **503 + Retry-After** instead of
    piling up.
  - Each request has a **timeout** (`REQUEST_TIMEOUT_S`, 30 s) → 504.
- **Errors:**
  - LLM/OpenAI failure → 502 with a short reason;
  - missing API key → `/ask` 503 while `/search` still works;
  - Qdrant down mid-request → 503, and `/health` says so.
  - No stack traces or secrets in responses or logs.
- **Ops:**
  - Binds to `127.0.0.1`.
  - Optional API key header (`RAG_LAB_API_KEY` in .env; when it's set, the key is required).
  - One structured JSON log line per request: id, route, latency, cost, status. The question
    text is not logged.
- **Not in scope (proposed for later):** a Docker image for the API. The build downloads a
  torch base of ~1 GB+, so it gets asked for separately. Also authentication beyond an API key,
  streaming responses, and rate limiting (Phase 10).
- **Tests (no network, no models):**
  - FastAPI `TestClient` with Phase 6's tiny-corpus fakes (in-memory Qdrant, fake embedder and
    cross-encoder, scripted LLM);
  - response schema and citation mapping;
  - /health states (ok / degraded / not ready);
  - 422 on bad input;
  - semaphore → 503, timeout → 504, LLM error → 502;
  - API key enforcement.
- **`scripts/benchmark_table.py`:** recomputes each canonical run's metrics from its
  `retrieval.jsonl` / `answers_run*.jsonl` with the current metrics code (union-coverage ruler).
  - It writes the README table between markers; `--check` fails if the README is stale, and a
    test runs it.
  - Canonical runs:

    | phase | dev v2 | test |
    |---|---|---|
    | 1 | v2-P1 | test-P1 |
    | 2 | v2-P2 | test-P2 |
    | 3 | v2-P3 / A0-phase3 | test-P3 |
    | 4 | R1-minilm / A1-minilm | test-P4 |
    | 5 | S0-parity (= R1) | — |
    | 6 | P6-default | — |
    | 7 | API run | test-P7 (if approved) |

  - Cells with no run show "—" and say why.

### README (rewrite; the corpus and rebuild sections are kept)
- **What it is:** a hybrid RAG system over 4 table-tennis sources, built phase by phase with
  pre-registered hypotheses and a held-out test set.
- **Architecture diagram** (Mermaid): question → router (rules-first) → hybrid search in Qdrant
  (dense bge-small + BM25 sparse, server-side RRF) → MiniLM cross-encoder (top 50 → 5) →
  gpt-4.1-mini with citations. Langfuse traces each node; FastAPI in front.
- **Quickstart:** `docker compose up -d qdrant` → indexer → `uvicorn` → curl examples.
- **Benchmark table (generated):** hit@5, MRR, grounded, faithfulness and p50 latency per
  phase, on dev v2 and test.
- **Key findings:**
  - **Union-coverage metric fix:** the evaluation ruler itself was wrong, and fixing it changed
    the conclusions.
  - **Eval audit:** dev gains of 57→79% hit@5 became 68→68% on the blind test set, which is why
    the test set is used once per phase.
  - **Reranking:** the one change that held on test, grounded 74→82%.
  - **HyDE rejected:** it invents facts on trap questions.
  - **Routing and hard filters not adopted:** the misroute cost exceeds the gain.
  - **Qdrant:** RRF ranks from 0 (k+1), near-duplicate editions break HNSW and tie-based
    parity; exact search is enough at 80k chunks.
  - **Grader + retry not adopted:** it created a false abstention.
- **Honest limits:** 92 dev / 42 test questions (sign tests rarely reach p<0.05), an LLM judge
  with hand-checked disagreements, generator variance (only 39/92 identical answers across
  runs at temperature 0).

### Experiments (dev v2)
| id | what | cost |
|---|---|---|
| A0 | Parity: `/search` vs `run_eval` on P6-default. Top 5 must be identical on 92/92; ranks 6–20 compared up to ties, since server-side RRF orders ties freely, as seen in Phase 6 | free |
| A1 | Latency: `/search` p50/p95 vs in-process (HTTP + JSON overhead); cold-start time with and without warm-up | free |
| A2 | Concurrency: 1/2/4/8 concurrent clients on `/search` → throughput, p50/p95, 503s; sets `MAX_CONCURRENCY` | free |
| A3 | Failure drills: Qdrant stopped then restarted, missing API key, LLM timeout (scripted) → status codes and `/health` | free |
| A4 | `/ask` smoke on 5 dev questions: schema, citations resolve, cost and trace id present | ~$0.01 |
| T1 | **Test-set use #3**, once, for the served system: the 42 test questions through the same pipeline config the API serves. Retrieval and answers, judged as in test-P4 | ~$0.31, **asked first** |
| D1 | *Optional:* dev v2 answer evals for P1 and P2, so the dev Grounded and Faithfulness columns have no gaps | ~$0.50, **asked first** |

### Hypotheses (pre-registered)
| # | prediction | confidence |
|---|---|---|
| H1 | A0: `/search` returns run_eval's top 5 on 92/92, and the top 20 differs only by ties | high |
| H2 | A1: the API adds ≤ 5 ms p50 over in-process `retrieve`. Cold start (two models + Qdrant check + chunk load) is 5–15 s; with warm-up the first request is within 20% of steady state, without it ≥ 2× slower | medium |
| H3 | A2: the cross-encoder is CPU-bound, so throughput plateaus at ~3–5 req/s by 2–4 concurrent clients. Beyond the cap p95 grows linearly with queue length until the queue timeout returns 503s instead of unbounded latency | medium |
| H4 | A3: with Qdrant stopped, `/health` turns 503 within one probe and `/search` returns 503 (not 500). After `docker compose start` both recover without restarting the API (the client reconnects) | medium |
| H5 | T1: the served system scores like test-P4 on test (grounded 82% ± 7 points, sign test n.s.), because retrieval is R1 up to ties (Phase 6: top 5 changed on 1/92 dev questions). Generator variance dominates any difference | medium-high |

### Adoption / done criteria
- **The API ships** if H1 holds (identical top 5), every failure drill returns the designed
  status code, and all tests pass.
- **`MAX_CONCURRENCY`** = the smallest cap at which A2's throughput is within 10% of its peak.
- **The README is done** when `benchmark_table.py --check` passes and every number in the key
  findings links to its LAB_NOTES section.

### Risks
- **torch threads × concurrent requests** can oversubscribe the CPU. A2 measures it;
  `torch.set_num_threads` may be needed.
- **Starlette threadpool vs semaphore:** the cap must be enforced before work enters the pool.
- **Mermaid** renders on GitHub but not in every viewer, so a plain-text fallback is kept.
- **The table depends on canonical runs:** when a phase has no test run (5, 6), the reason is
  stated next to the "—" rather than inventing a number.

## Phase 7 log — Build, A0–A4, test-set use #3 (2026-12-04, $0.31)

### Housekeeping
- Dropped the Phase 6 experiment collections (`rag_lab_p3`, `_int8`, `_m32`) and their local
  manifests. Qdrant now holds only `rag_lab_p3_idf` (398 MB on disk).

### Build
- **`phases/phase7_api/`** (FastAPI 0.165, uvicorn 0.55):
  - `settings.py`: env/.env, API key never printed.
  - `schemas.py`.
  - `service.py`: one pipeline, warm-up, thread-safe graph calls, error classification.
  - `app.py`: `/ask`, `/search`, `/health`; a gate with its own thread pool, a semaphore, a queue
    timeout → 503 + Retry-After, and a request timeout → 504. A timed-out run keeps its slot
    until its thread really ends.
    - Error mapping: 401, 422, 502, 503, 504, and 500 with a request id; never a traceback.
    - One JSON log line per request, without the question text.
  - `bench.py`: A0–A4 against a real uvicorn subprocess.
- **Deviation from the plan:** the table generator lives in `src/rag_lab/eval/benchmark_table.py`
  (shared eval code, importable by a test), not `scripts/`.
  - It reads the per-question metrics stored in each run instead of recomputing them, because
    recomputing would mean loading every phase's index. It refuses any run scored before the
    union-coverage ruler.
  - It applies approved `hand_grades.jsonl`, which reproduces the logged 81.5% / 87.0%.
- **Phases 1–3 latency:** they never recorded retrieval latency, so their dev v2 retrieval was
  re-run (`v2-P1/2/3-latency`).
  - Top 20 identical to the stored runs on 92/92 for each.
  - p50 is 10 / 11 / 11 ms.
- **Tests:** 11 new (10 API, 1 README-is-current). 159 pass.

### A0 — Parity: `/search` (real server) vs the in-process run P6-default
- Top 5 identical on **92/92**; top 20 on 91/92.
- The one difference, n59 at rank 17, is a tie: two chunks share the 50th RRF score exactly, and
  Qdrant alternates between them (2 different pools in 8 identical calls). It's the same
  server-side tie order seen in Phase 6.

### A1 — Latency and cold start (dev v2, sequential)
| | warm-up on | warm-up off |
|---|---|---|
| process start → healthy | 6.8 s (service 5.1 s, of which warm-up 4.2 s) | 2.7 s |
| first request | 303 ms (1.04× steady) | **4,029 ms (14×)** |
| steady p50 / p95, client | 291 / 340 ms | 286 / 343 ms |
| HTTP + JSON overhead p50 / p95 | **1.5 / 2.4 ms** | 1.5 / 2.0 ms |

### A2 — Concurrency: 8 clients, 92 requests, by `MAX_CONCURRENCY`
| cap | throughput | client p50 / p95 | queued p50 | pipeline p50 |
|---|---|---|---|---|
| 1 | 3.79 req/s | 2,129 / 2,547 ms | 1,874 ms | **287 ms** |
| 2 | 3.91 | 2,142 / 2,480 | 1,621 | 541 |
| 4 | 3.84 | 2,124 / 2,545 | 1,053 | 1,088 |
| 8 | 3.69 | 2,225 / 2,594 | 0 | 2,219 |
| 1 client, cap 2 | 3.68 | 299 / 355 | — | 296 |

- Throughput is flat: one run already uses every core (torch intra-op threads), so parallel runs
  only time-slice.
- **By the pre-registered rule** (smallest cap within 10% of the peak), the cap is 1, now the
  default. It also gives the lowest per-request pipeline time.
- **Overload** (cap 1, 2 s queue timeout, 24 clients, 184 requests): 62 served, 122 rejected
  with 503 + Retry-After. Served requests p95 2.3 s, bounded by the queue timeout instead of
  growing with the queue.

### A3 — Failure drills (real server, real Docker)
| drill | result |
|---|---|
| Qdrant stopped under a running API | `/health` 503 `unavailable` in 51 ms; `/search` 503 `backend_unavailable` + Retry-After in 25 ms |
| Qdrant restarted | `/search` 200 again after 1.8 s, `/health` 200, API not restarted (same process) |
| no LLM key (`OPENAI_API_KEY=`) | `/ask` 503 `llm_not_configured`, `/search` 200, `/health` `llm_configured: false` |
| request timeout 50 ms | `/search` 504 in 61 ms; `in_flight` back to 0 once the thread finished |
| LLM failure / unexpected error | 502 / 500 with request id (unit tests: scripted `openai.APIConnectionError`, ZeroDivisionError) |

### A4 — `/ask` smoke (5 dev questions, tracing on, $0.0036)
- 5/5 returned 200.
- Every citation label resolves to a returned source, and the `cited` flags match the labels.
- No invalid citations; 5/5 Langfuse trace ids.
- p50 3.0 s, mostly generation (1.1–3.7 s).

### T1 — Test-set use #3: the served configuration (`phase6_qdrant`, C1) on the 42 held-out questions
- **Retrieval** (`test-P7` vs `test-P4`): hit@5 75%, MRR 0.60, hit@20 88%; top 5 identical on
  42/42; ranks 0/0.
- **Answers:** grounded **82.1% vs 82.1%**; up/down 1/1 (t40 partial → correct, t42 correct →
  partial; both faithful), p = 1.00; faithful 98%.
- Answer texts identical on 23/42 (generator variance). Cost $0.307; retrieval p50 288 vs 279 ms.
- Only ids and labels were read; the test set's hash is unchanged (`cc67970f341a…`).
- The comparison is in `results/phase6_qdrant/test-P7/compare_vs_test-P4.md`.

### Hypotheses
| # | prediction | result |
|---|---|---|
| H1 | `/search` = run_eval top 5 on 92/92; top 20 differs only by ties | **Held.** 92/92; the 1 top-20 difference is a verified rank-50 RRF tie |
| H2 | API adds ≤ 5 ms; cold start 5–15 s; with warm-up the first request is within 20% of steady, without it ≥ 2× | **Held.** +1.5 ms; 6.8 s; 1.04× vs 14× |
| H3 | Throughput plateaus at ~3–5 req/s by 2–4 clients; beyond the cap, 503s instead of unbounded latency | **Held, more strongly than predicted.** The plateau (3.7–3.9 req/s) is reached at cap 1; extra concurrency only adds per-request latency |
| H4 | Qdrant stopped → `/health` 503 within one probe, `/search` 503 (not 500); recovery without an API restart | **Held.** 51 ms / 25 ms; recovered in 1.8 s |
| H5 | Test grounded within 82% ± 7, n.s.; generator variance dominates | **Held.** 82.1%, 1/1, retrieval identical |

### Done criteria
- **The API ships:** H1 holds, every drill returned its designed status, and 159 tests pass.
- **`MAX_CONCURRENCY` = 1.**
- **README:** rewritten, with the architecture (Mermaid plus a text fallback), the generated
  benchmark table, 7 key findings with pointers to LAB_NOTES, honest limits and a quickstart.
  `benchmark_table --check` passes, and a test enforces it.
- **Correction while writing the README:** my draft said the audit found dev questions "written
  with the corpus open". That's wrong. The audit found that every variant was chosen and scored
  on the same 30 questions, plus one answer from model memory. Fixed before committing.
- **Phase 7 closed.**
- **Cost this phase:** $0.31 (T1) + $0.004 (A4).

## Phase 8 — Production architecture, conversational agent, Langfuse experiments (plan, 2026-12-05, before any code; approved)

Checkpoint before this phase: `v1.0` (tag on `91d388a`).

### What the codebase looks like now (inspected)
- **Size:** 7,171 lines under `src/rag_lab`, of which 4,630 are in `phases/`. 159 tests (135
  test functions + parametrisations) in 14 files.
- **The served path (C1) spans five phase folders:**
  - Phase 3: chunkers (`structure.py`, `windows.py`), BM25, `DenseIndex`, RRF, the generation
    prompt, index build/load.
  - Phase 4: the cross-encoder reranker; `SearchQuery` / `QueryCache`.
  - Phase 5: `SearchBackend` / `SearchFilter`, the LangGraph graph, the router, tracing.
  - Phase 6: `QdrantBackend`, the indexer.
  - Phase 7: the API.
- **Config is a 4-level inheritance chain:** `Phase6Config ← Phase5Config ← Phase4Config ←
  Phase3Config`. To know the served settings you have to read four files.
- **Phases 1–2 are self-contained historical copies.** Phase 2 has its own `bm25.py` and
  `fusion.py`, nearly identical to Phase 3's.
- **`eval/` depends on `phases/` only through the registry** (`load_pipeline` in `run_eval` and
  `rejudge`). `benchmark_table` reads only `results/` paths, so moving code can't affect it.
- **Installed:** langgraph 1.2.25, langgraph-checkpoint 4.3.2 (`InMemorySaver`), langchain-core
  1.9.0 (`ChatPromptTemplate`), langfuse 5.3.0 (`create_dataset`, `create_dataset_item(id=…)`,
  `run_experiment(task, evaluators)`, `create_score`, `langfuse.langchain.CallbackHandler`).
- **Not installed:** `langgraph-checkpoint-sqlite` (persistent memory), `langchain-openai`.

### Milestone 1 — Domain-layered refactor (no behaviour change)
Target layout. Every module named here is existing code moved with `git mv`, so `git log --follow`
keeps its history, unless marked *new*.

```
src/rag_lab/
  core/        config.py (new: one flat RAGConfig with the adopted values), types.py, paths.py,
               llm.py, embeddings.py, corpus.py             <- common/*
  ingestion/   sources/ (download_pdfs, wikipedia, reddit, normalize) <- ingest/*
               chunking/ (structure.py, windows.py)          <- phase3_chunking
               index.py (embed + BM25 build/load of the Phase 3 index) <- phase3_chunking/index.py
               qdrant_indexer.py                             <- phase6_qdrant/indexer.py
  retrieval/   bm25.py, dense.py (DenseIndex), fusion.py (rrf) <- phase3_chunking
               backends.py (SearchFilter, SearchBackend, NumpyBackend, hybrid) <- phase5_routing/backend.py
               qdrant.py (QdrantBackend)                      <- phase6_qdrant/backend.py
               rerank.py (CrossEncoderReranker)               <- phase4_rerank/rerank.py
  agent/       state.py, nodes.py, graph.py, prompts.py, memory.py, tracing.py (new; Milestone 2)
  api/         app.py, schemas.py, service.py, settings.py    <- phase7_api
  eval/        unchanged files, plus langfuse_datasets.py and the experiment runner (Milestone 3)
  experiments/ phases/phase1_baseline … phase7_api (frozen), bench scripts, the router / grader /
               filters / query transforms that were measured and not adopted
```

- **How the frozen phases keep working.** When a file moves into a production module, its old
  path in `experiments/phases/` becomes a short re-export (`from rag_lab.retrieval.bm25 import *
  # moved in Phase 8`).
  - No other line of experiment code changes, so the `phase*` registry names, `run_eval
    --phase phase4_rerank` and every `results/*/config.json` stay valid.
  - Phases 1–2 keep their own copies untouched.
- **Index data stays where it is** (`data/indexes/phase3_chunking/<variant>`, Qdrant
  `rag_lab_p3_idf`). Those are artifacts, not code.
- **`core/config.py` `RAGConfig`:** one frozen dataclass with every value the served system uses
  (chunk variant, models, BM25 params, RRF k, rerank depth, Qdrant C1 options, generation).
  - A test asserts each field equals `Phase6Config()`'s, and that `index_dir` and the collection
    name match, so the flat config can't drift from the measured one.
- **Dependency rule:**
  - Allowed: `core ← ingestion ← retrieval ← agent ← api`; `eval` may use all of them;
    `experiments` may import production code.
  - Forbidden: production code importing `experiments`. A test walks the AST of every
    production module to enforce this.
- **Tests:**
  - All 159 keep passing. Test files change only in import lines. A check shows the diff of
    `tests/` contains nothing but `from rag_lab…` lines.
  - Tests stay in place; no test is deleted or weakened.
  - New: the config-equality test and the import-rule test.
- **Done in small steps,** each a commit with a green suite: `core` → `retrieval` →
  `ingestion` → `api` → `experiments`.

### Milestone 2 — Idiomatic LangGraph + LangChain, multi-turn memory
- **`agent/state.py`:**

  ```python
  class AgentState(TypedDict):
      messages: Annotated[list[AnyMessage], add_messages]  # the conversation (checkpointed)
      question: str        # this turn, as typed
      search_query: str    # = question on standalone turns; the rewrite on follow-ups
      retrieved: list[dict]  # chunk ids + scores (small, JSON-safe); text is loaded from the index by id
      answer: dict         # text, citations [{label, chunk_id}], invalid_citations
      timings: Annotated[dict, add_numbers]; costs: Annotated[dict, add_numbers]
  ```

  Retrieved chunks are stored by id, not as objects, so checkpoints stay small and serialisable.
- **`agent/prompts.py`:** `ChatPromptTemplate`s.
  - `ANSWER_PROMPT` reproduces R1's system and user messages byte for byte; a test compares it
    with `build_messages` on all 92 dev questions.
  - `CONTEXTUALIZE_PROMPT` (v1): "rewrite the latest question as a standalone search query using
    the conversation; if it is already standalone, return it unchanged". It sees the last 6
    messages.
- **`agent/nodes.py`:** `contextualize_query`, `retrieve` (embed → Qdrant hybrid, server-side
  RRF), `rerank` (MiniLM, top 50 → k), `generate` (R1 prompt → answer + citations parsed into
  `{label, chunk_id}` objects).
- **`agent/graph.py`:** `START →(conditional)→ contextualize_query | retrieve → rerank →
  generate → END`.
  - The edge routes to `contextualize_query` only if the thread has earlier turns (prior
    messages exist before this question).
  - First turns and stateless calls never run it: zero LLM calls before retrieval, which keeps
    R1's latency and output.
- **`agent/memory.py`:** a checkpointer keyed by `thread_id`.
  - `InMemorySaver` in tests and by default.
  - `SqliteSaver` (decision D3) so conversations survive an API restart.
  - The API's `POST /ask` takes an optional `thread_id` and returns it. No `thread_id` means a
    stateless single turn.
- **`agent/tracing.py`:** Langfuse's LangChain `CallbackHandler`, so every node and LLM call is a
  span with no hand-written span code. Off unless configured, as now.
- **The API's service switches** from `Phase6Pipeline` to the agent. `run_eval` gets a
  `production` registry entry (an adapter with the same `retrieve`/`answer` interface), so every
  existing eval tool works on it.

**Multi-turn eval set `eval/dialogues_v1.jsonl`** (18 dialogues, dev only, written by me, so not
blind):
- **Every final turn's gold is a dev v2 question's gold**, referenced by id, so evidence and
  `check_gold` are reused and no new gold is invented. Earlier turns set up the context.
- **Four kinds:**

  | kind | count | example |
  |---|---|---|
  | pronoun / coreference | 6 | "Who won it in 2019?" |
  | ellipsis / edition switch | 5 | "And in the 2018 handbook?" |
  | entity carried across sources | 3 | LARC row → rulebook rule |
  | topic switch | 4 | a standalone question in turn 2, which tests that rewriting does no harm |

- **Never touches `eval/holdout/`.**

### Milestone 3 — Langfuse Datasets + Experiments (self-hosted, localhost:3000)
- **`eval/langfuse_datasets.py`** uploads the 92 dev v2 questions (and later the dialogues) as
  dataset `rag-lab-dev-v2`:
  - item id = question id, so re-running updates instead of duplicating;
  - input = the question;
  - expected output = gold answer + evidence snippets;
  - metadata = type, set (blind/v1), sources, answerability.
- **Guards:**
  - It refuses any path under `eval/holdout/`.
  - It refuses a `LANGFUSE_BASE_URL` that isn't localhost, so the data never leaves this machine.
- **`run_eval --langfuse-dataset rag-lab-dev-v2 --run-name …`** wraps each item in
  `langfuse.run_experiment(task=…, evaluators=…)`:
  - **The task** runs the pipeline (traced through the CallbackHandler).
  - **The evaluators** return `Evaluation`s computed by our existing `metrics.py` and judge:
    `hit_at_5`, `mrr`, `latency_ms` and `cost_usd` always; `grounded` and `faithfulness` in full
    mode.
  - **Run-level evaluators** give the means.
  - `max_concurrency` is 1–2, because the pipeline is CPU-bound.
  - `results/` stays the source of truth: the same `retrieval.jsonl` / `answers_run1.jsonl` are
    written as today, so `compare`, `benchmark_table` and the tests are unaffected.
- **Optional, free backfill:** import the canonical historical runs (P1–P4 and P6 on dev v2)
  as Langfuse dataset runs, using a task that returns the stored output for each item. Phases
  1–7 then sit side by side in the Experiments UI. These are marked "imported": they have scores
  but no live spans.

### Experiments
| id | what | cost |
|---|---|---|
| R0 | Refactor parity: 159 tests; re-run dev retrieval for P3 (`v2-P3`), R1 (`A1-minilm`) and C1 (`P6-default`) through the moved code; `benchmark_table --check`; import rule; test diff shows imports only | free |
| G0 | Agent single-turn parity on 92 dev questions vs `P6-default`: top 5, top 20 up to ties, the messages sent to the LLM (captured with FakeLLM), LLM calls before retrieval, latency | free |
| M1 | Multi-turn retrieval, last turn of 18 dialogues, three conditions: **raw** (follow-up text as typed, no memory), **contextualized** (the agent), **oracle** (the original standalone dev question = R1) → hit@5, MRR, wins/losses, per kind; rewrite latency and cost | ~$0.01 |
| M2 | Multi-turn answers: judge the contextualized last turns, compare with the oracle answers | ~$0.10, optional (D5) |
| M3 | Memory: two threads interleaved stay isolated; checkpoint size per turn; persistence across an API restart (only with SqliteSaver) | free |
| L1 | Dataset upload twice → still 92 items; holdout and non-localhost guards refuse | free |
| L2 | Experiment run, retrieval mode: 92 traces each linked to its item, 4 scores each; Langfuse aggregates = local `results/` to rounding; per-item overhead | free |
| L3 | Experiment run, full mode: + `grounded`, `faithfulness` | ~$0.65, optional (D5) |

No test-set use is planned: the single-turn system doesn't change. If G0 shows that it did, the
agent isn't adopted, so test use #4 isn't needed either.

### Hypotheses (pre-registered)
| # | prediction | confidence |
|---|---|---|
| H1 | R0: the refactor is behaviour-neutral. 159/159 pass with only import lines changed in tests; re-runs of P3/R1 reproduce the stored top 20 on 92/92; C1 reproduces the top 5 on 92/92 (top 20 up to the known RRF ties); `benchmark_table --check` passes untouched | high |
| H2 | G0: the agent's single turn equals C1. Top 5 92/92; LLM messages byte-identical on 92/92; 0 LLM calls before retrieval; p50 retrieval latency within +5 ms of `P6-default` (LangGraph + CallbackHandler overhead) | high |
| H3 | M1: without memory, follow-ups fail. Raw last-turn hit@5 is ≥ 30 points below the oracle on the 14 dependent dialogues. Contextualizing recovers to within 10 points of the oracle and beats raw by a sign test p < 0.05. On the 4 topic switches it changes the top 5 on ≤ 1 | medium |
| H4 | M1: a follow-up costs one gpt-4.1-mini call: +0.5–1.5 s p50 and < $0.0005. First turns pay nothing (by construction, checked in G0) | medium-high |
| H5 | M3: threads never leak into each other. With ids-only state a checkpoint is < 20 KB per turn; with SqliteSaver a conversation continues correctly after an API restart | medium-high |
| H6 | L1/L2: the upload is idempotent (92 after two uploads). Every run item has a trace and 4 scores, Langfuse's means equal `results/` to 3 decimals, and logging adds ≤ 5 ms per item outside the measured pipeline latency | medium |

### Adoption rules
- **Milestone 1 merges** only if H1 holds completely. Any non-tie difference stops it and gets
  investigated.
- **The agent replaces `Phase6Pipeline`** in the API only if H2 holds: top 5 92/92 and identical
  prompts.
- **`contextualize_query` is adopted for follow-ups** if it beats raw (p < 0.05, or ≥ +20 points
  hit@5) and costs the topic switches ≤ 1 question.
- **The Langfuse experiment runner is kept** if H6's aggregates match `results/`. If they don't,
  `results/` stays authoritative and the mismatch is reported.

### Decisions needed from you
| # | question | my recommendation |
|---|---|---|
| D1 | Test files may change in import lines only (they must, if modules move)? | yes, with the imports-only diff check |
| D2 | Model calls: keep our `common.llm` client behind the `ChatPromptTemplate`s, or switch to `langchain-openai` `ChatOpenAI`? | keep ours: it has the cost table, seeds, caching, FakeLLM for $0 tests, and no new dependency. Prompts are LangChain-native either way; the CallbackHandler traces the nodes |
| D3 | Add `langgraph-checkpoint-sqlite` (one small download) so conversations survive restarts? | yes (`data/checkpoints.sqlite`, git-ignored); `InMemorySaver` stays for tests |
| D4 | "Structured citation generation": parse `[S#]` into typed `{label, chunk_id}` objects (no prompt change, keeps parity), or a schema-constrained output prompt (a new generator, needs a paid A/B ~$0.65)? | parse now (parity holds); the schema-constrained variant is a candidate for a later phase |
| D5 | Paid runs: M2 (~$0.10) and L3 (~$0.65)? | M2 yes, since it's what tells us follow-up *answers* work; L3 optional |
| D6 | Backfill historical runs into Langfuse as imported experiments (free)? | yes |

**Approved 2026-12-05:** D1 yes; D2 keep our client; D3 add the SQLite checkpointer; D4 parse
`[S#]` now; D5 run M2 and skip L3; D6 yes.

### Risks
- **A big refactor hides behaviour changes.** Mitigated by small commits, re-export shims and
  R0's reproduction runs.
- **Checkpointing `RetrievedChunk` / numpy objects** fails serialisation or bloats the database.
  Mitigated by storing ids only.
- **Rewriting a standalone follow-up can change a working query.** The topic-switch dialogues
  measure exactly that.
- **Langfuse `run_experiment` runs tasks concurrently** (default 50). It must be capped, or the
  CPU-bound pipeline thrashes and latency scores become meaningless.
- **The dialogue set is small (18) and written by me.** M1's sign test has little power, so
  results are reported per dialogue.

## Phase 8 log

### Milestone 1 — Domain layout (commits `3b29c38`, then this one)
- `common` → `core` (`config.py` → `core/paths.py`; new `core/config.py` holds `apply_overrides`
  and `RAGConfig`); `ingest` → `ingestion/sources`; `phases` → `experiments/phases`; the phase
  registry → `eval/registry.py`.
- Adopted code moved with `git mv` (history kept): BM25, fusion and dense search →
  `retrieval/{bm25,fusion,dense}.py`; NumPy and Qdrant backends → `retrieval/{backends,qdrant}.py`;
  the MiniLM reranker → `retrieval/rerank.py`; chunkers → `ingestion/chunking/`; index build/load
  → `ingestion/index.py`; the Qdrant loader → `ingestion/qdrant_indexer.py`; prompt and citation
  parsing → `agent/sources.py`.
- Every old module path still works. Pure modules are aliases (`sys.modules[old] = new`: the
  same object, so a monkeypatch through either name hits both); `phase3_chunking.index` and
  `phase6_qdrant.indexer` re-export and keep their phase-config command lines.
- `RAGConfig`: one flat dataclass of the served settings, typed by production modules. A test
  checks every field equals `Phase6Config()`'s, except the three new conversation settings.
- A test parses every production file (core, ingestion, retrieval, agent, api, eval) and fails if
  any imports `rag_lab.experiments`.
- Tests: 159 → 171 (12 architecture tests). Existing test files changed in import lines only
  (one `__import__("rag_lab.experiments.phases")` string included).

### R0 — Refactor parity (free)
| re-run | vs | top 5 | metrics | top 20 |
|---|---|---|---|---|
| `R0-P3` (phase3_chunking) | `v2-P3-latency` | 92/92 | 92/92 | 92/92 |
| `R0-R1` (phase4_rerank, minilm) | `A1-minilm` | 92/92 | 92/92 | 92/92 |
| `R0-C1` (phase6_qdrant) | `P6-default` | **90/92** | 90/92 | 76/92 |
| `R0-C1` | `R0-C1-pre`: the commit before M1, run today on the same Qdrant | 92/92 | 92/92 | 89/92 |
| `R0-C1` | `R0-C1b`: the refactored code, run again | 92/92 | 92/92 | 90/92 |

- **C1 drifted, the code didn't.** The pre-refactor code run today matches the refactored code
  (top 5 and metrics 92/92, identical scores on every shared chunk). Both differ from the
  stored `P6-default` by the same amount.
- **Mechanism (verified on all 12 affected questions):** every difference in Qdrant's sparse
  top 50 is an exact BM25 tie at rank 50 (q05: a 46-way tie; q07: 5-way). Single-term IDF and
  every per-chunk score equal the NumPy BM25 to float precision. Qdrant orders tied points by
  internal segment order. That order changed when Phase 7's A3 drill restarted the container
  (23:28, after `P6-default` at 22:33 and A0; `test-P7` ran after it). The reranker then sees a
  different 50th candidate. On q05 and q07 that candidate lands in the top 5, without changing
  the hit or rank of the evidence.
- Aggregates are unchanged: dev hit@5 86.4%, MRR 0.695 for `P6-default`, `R0-C1` and `R0-C1b`
  alike. `benchmark_table --check` passes untouched.
- Re-running the same code also varies (top 20 on 90/92), from the same ties.

**H1 fails as written** on one clause ("C1 reproduces the top 5 on 92/92": 90/92). The adoption
rule's test passes: every difference is a verified tie, and none comes from the refactor. M1 is
committed under that reading. It is a post-hoc reading and **needs your confirmation**, like the
Phase 6 parity amendment.

**Pre-registered before G0 (amendment):** G0 compares the agent with a same-day C1 run
(`R0-C1`), not `P6-default`, because the stored run predates the tie reshuffle. The criterion is
unchanged: top 5 92/92 and byte-identical prompts. A residual top-20 difference counts only if
it is a verified tie.

**Follow-up worth considering:** a deterministic tie-break. Fetch the sparse top `candidates + m`
and cut it client-side by (score, chunk id), or sort ties by id in the server query. This would
make the served pool reproducible across restarts. Not done here, because it changes C1.

### Milestone 2 — The agent (LangGraph + LangChain prompts + per-thread memory)
- **`agent/graph.py`:** `START →(thread has earlier turns)→ contextualize → retrieve → generate
  → END`; first turns and stateless calls skip `contextualize`. One set of nodes, compiled three
  ways:
  - `chat`, with a checkpointer: `ask(question, thread_id)`;
  - `single`: `answer()`, what run_eval scores;
  - `retrieval`: `retrieve()` / `search()`.

  `RAGAgent` has the phase-pipeline interface, so it is registry entry **`production`**.
- **`agent/state.py`:** ids and scores only, plus the answer text and finished turns.
  - The generator's prompt is rebuilt from the hits on demand.
  - Conversations checkpoint once per finished turn (`durability="exit"`), so a turn that fails
    midway leaves the thread at its last complete turn.
- **`agent/prompts.py`:** `ANSWER_PROMPT` is a `ChatPromptTemplate` that renders the Phase 3–7
  messages byte for byte (tested, including braces in chunk text). `CONTEXTUALIZE_PROMPT` v1 reads
  the last 3 turns, i.e. 6 messages; answers in the history are cut at 600 characters.
- **`agent/nodes.py`:** a failed rewrite searches the raw message. `[S#]` markers are parsed into
  typed `Citation{label, rank, chunk_id}`, which agree with the Phase 3 parser (tested).
- **`agent/memory.py`:** `InMemorySaver` by default; `SqliteSaver` at `data/checkpoints.sqlite`
  for the API (D3; `langgraph-checkpoint-sqlite` 3.1.3 installed).
- **`agent/tracing.py`:** Langfuse `CallbackHandler` per invoke, with the thread id as the
  Langfuse session. Our own LLM calls are recorded as generations. Only a localhost server is
  used.
- **`retrieval/search.py`:** the served search path (embed → hybrid → rerank) and
  `build_backend` with the NumPy fallback.
- **`api/`:** the production API on the agent.
  - `POST /ask` takes an optional `thread_id`; without one, a turn is stateless.
  - New `GET /threads/{id}`; responses add `citation_refs`, `search_query` and `rewritten`; new
    setting `RAG_LAB_MEMORY`.
  - Phase 7's API stays frozen in `experiments/phases/phase7_api`.
- Tests: 171 → 191 (agent 12, API 8).

### G0 — Single-turn parity (free, against same-day C1 per the amendment above)
| check | result |
|---|---|
| top 5 vs `R0-C1` / `G0-ref` (run_eval, retrieval) | 92/92 / 92/92; metrics 92/92; top 20 88/92 and 90/92 (the rank-50 BM25 ties) |
| top 5 vs `Phase6Pipeline` in the same process (FakeLLM answers) | 92/92 |
| messages sent to the generator, byte-identical | 92/92 (re-checked after the state change below) |
| LLM calls before retrieval | 0 / 92 |
| retrieval latency, paired and interleaved (276 pairs) | agent − Phase 6 median +0.48 ms (IQR −5.3 to +8.1), slower in 54% of pairs |

Unpaired p50s were too noisy to test the +5 ms claim: two runs of the same C1 code differ by
12.7 ms. Hence the paired measurement. Graph overhead inside the agent is 0.65 ms (p50).

**H2 holds.** The agent replaces `Phase6Pipeline` in the API.

### M1 + M2 — 18 dialogues, last turn (gpt-4.1-mini rewrites and answers, gpt-4.1 judge; $0.1236)
| kind | n | raw hit@5 | contextualized | oracle | raw MRR | ctx MRR | oracle MRR |
|---|---|---|---|---|---|---|---|
| coreference | 6 | 67% | 83% | 100% | 0.26 | 0.83 | 0.89 |
| ellipsis / edition switch | 5 | 0% | 100% | 100% | 0.00 | 0.84 | 0.84 |
| cross-source | 3 | 67% | 33% | 100% | 0.40 | 0.33 | 0.73 |
| **dependent (14)** | 14 | **43%** | **79%** | 100% | 0.20 | 0.73 | 0.84 |
| topic switch | 4 | 75% | 75% | 75% | 0.62 | 0.62 | 0.62 |

- **Contextualized vs raw (dependent):** 6 wins, 1 loss on hit@5, sign test p = 0.12. MRR 0.20 →
  0.73.
- **Topic switches:** the rewrite changed the top 5 on 1/4 and lost no hit.
- **Rewrite cost:** 15/18 rewrites changed the message; p50 1.14 s, $0.00015 per rewrite.
- **Where it fails:** all three dependent misses, and the one loss to raw, come from the rewrite
  losing or changing an entity.
  - **d06:** dropped the supplier ("Tuttle" sat two turns back).
  - **d13:** dropped "Harmeet Desai", the anchor that retrieves the Commonwealth Games venue
    passage.
  - **d14:** "corrected" *Moregard* to *Möregårdh*, which BM25 no longer matches (raw ranked the
    evidence 5th).

  d14 breaks the prompt's own rule 2 ("keep every specific term unchanged").
- **M2 answers (last turn, judged against the dev question):** grounded 72.2% contextualized vs
  80.6% for the stored single-turn R1 answers to the same 18 questions; faithful 94% vs 100%.
  - The gap sits in the dialogues whose retrieval moved: d10, d11, d14.
  - d17's answer is better than the oracle's (partial vs wrong).
- **Spend:** $0.1236 for M1 + M2. The plan estimated ~$0.11; history turns are answered for real,
  which the estimate missed.

| H | result | verdict |
|---|---|---|
| H3 | raw is 57 points below the oracle (predicted ≥ 30) ✓; contextualized recovers to 21 points below (predicted ≤ 10) ✗; p = 0.12 (predicted < 0.05) ✗; topic switches change the top 5 on 1/4 (≤ 1) ✓ | **partly holds** |
| H4 | one gpt-4.1-mini call per follow-up: +1.14 s p50, $0.00015; first turns 0 calls | **holds** |

**`contextualize_query` is adopted** by the pre-registered rule: +36 points hit@5 (≥ +20) and no
topic-switch hit lost.

**Not done, deliberately:** a v2 prompt that copies entity names verbatim and keeps the last named
supplier or player. The 18 dialogues were written by me and are now spent as a tuning set. A v2
needs a fresh, preferably blind, dialogue set to be measured honestly.

### M3 — Memory (free; real index and Qdrant, FakeLLM, SqliteSaver)
- **Isolation:** two threads interleaved A1 B1 A2 B2 A3 B3. First turns ran no rewrite and every
  later turn did. Each thread's history held only its own turns.
- **Restart:** a second process continued thread A from the same file. It saw A's 3 turns, not
  B's, and rewrote the follow-up. Afterwards A had 4 turns and B still 3.
- **Size, first version:** 43 KB of SQLite per turn, with the latest checkpoint at 12.5 KB.
  - Cause 1: I had kept the generator's prompt in the state (~9 KB of source text). That broke
    the plan's ids-only design.
  - Cause 2: LangGraph checkpointed after every node, 4 per turn.
- **Size, after the fix:** the prompt is rebuilt from hits and checkpoints are written per turn.
  Now 2.4–3.3 KB per turn and ≤ 3.3 KB for the latest checkpoint. G0 was re-run afterwards: still
  92/92.
- **H5 holds** (after the fix): isolated, survives a restart, < 20 KB per turn. The pre-fix
  number is kept here because H5 was written against ids-only state, which the first version
  wasn't.

### Milestone 3 — Langfuse Datasets + Experiments (localhost:3000, free)
- **`eval/langfuse_datasets.py`:**
  - `upload`: dataset `rag-lab-dev-v2`, item id `rag-lab-dev-v2__<qid>`, so a re-upload updates
    items instead of copying them.
  - `run_experiment`: `Langfuse.run_experiment`, `max_concurrency=1`.
  - `server_means`: reads every trace's scores back from the server.
  - `backfill`: imports stored runs; the task returns the stored output.
  - **Guards:** any `eval/holdout` path is refused before it is opened; a non-localhost
    `LANGFUSE_BASE_URL` is refused before any request.
- **`run_eval --langfuse-dataset NAME`:**
  - The per-question work is unchanged (`retrieval_row` now shared with the plain path).
  - It runs as the experiment task; `results/` files are written as before, plus `timing.json`.
- **Scores:** `hit_at_5`, `mrr` (questions with evidence, as in results/), `latency_ms`,
  `cost_usd`; `grounded` and `faithfulness` in full mode. Run-level: means, p50 latency, total
  cost.
- **A wrong first read-back.** My first version queried scores by `experiment_id` and got 0. The
  scores are on the server but don't carry that id, so it now reads them per trace and waits for
  the asynchronous ingestion.

| check | result |
|---|---|
| L1: upload twice | 92 items after each upload |
| L1: holdout path / remote URL | both refused, before reading the file / before any request |
| L2: traces | 92/92 items traced and linked to their dataset item; agent nodes nested (trace=true) |
| L2: scores per item | 4 on the 88 questions with evidence, 2 on the 4 without (same rule as results/) |
| L2: server means vs `results/production/L2` | hit@5 0.863636 = 0.863636, MRR 0.694634 = 0.694634, latency mean 269.509 ms = 269.509 ms |
| L2: top 5 vs G0 | 92/92 |
| L2: overhead outside the measured latency | (24.97 − 24.79 s) / 92 = **2.0 ms per item** |
| backfill: P1, P2, P3, P4, P6, P8 dev runs | server hit@5 / MRR equal `results/` to 6 decimals for all six. P4 grounded: 0.880435 on the first import (judge only), **0.869565** after applying the 2 approved hand grades = the README table. The judge-only P4 import is still in Langfuse under its original name. |

- **Tracing cost inside the measured latency:** L2 (trace on) mean 269.5 ms vs L2-plain (off)
  259.4 ms, p50 292.7 vs 283.5. Unpaired runs here differ by ~12 ms with no change, so this is
  not resolved. Phase 5's paired measure was 0.2 ms.

**H6 holds** with one wording fix: "4 scores per item" is true for the items with evidence; the
other 4 get 2 scores by design. The Langfuse experiment runner is kept. `results/` remains the
source of truth.

### Phase 8 — Summary
| H | verdict |
|---|---|
| H1 refactor parity | fails as written on one clause (C1 top 5 90/92 vs a pre-restart run). Verified BM25 rank-50 ties; the code is identical to the pre-refactor commit on the same Qdrant. Post-hoc reading **accepted** (2026-12-05) |
| H2 single-turn parity | holds (92/92 top 5 and prompts, 0 calls, +0.48 ms) |
| H3 follow-ups | partly: 43 → 79% hit@5 (+36 points, adopted), but 21 points below the oracle and p = 0.12 |
| H4 rewrite cost | holds (1.14 s, $0.00015) |
| H5 memory | holds after removing the prompt from state (3.3 KB per turn, isolated, survives a restart) |
| H6 Langfuse | holds (server = results/ to 6 decimals, 2.0 ms per item) |

Spend in Phase 8: $0.1236 (M1 + M2). No test-set use.

**Follow-ups:**
- **Contextualize v2** (keep entity names verbatim; carry the last named entity), measured on a
  new blind dialogue set.
- **A deterministic tie-break** for the served first stage.
- **Optional L3** (full-mode experiment, ~$0.65).

**Decision (2026-12-05):** H1's post-hoc reading is accepted: the q05/q07 differences are BM25
rank-50 ties after the Qdrant restart, and the code matches the pre-refactor commit on the same
Qdrant. L3 is not run. **Phase 8 is complete.**

## Phase 8 follow-up (H7): contextualize prompt v2 (entity-preserving)

**Why:** M1's three dependent misses (d06, d13, d14) came from the rewrite dropping or altering a
named entity. v2 is written from those cases, so d01–d18 can't judge it fairly.

**Blind set first:** `eval/dialogues_v2.jsonl` (d19–d30) is written from 12 dev v2 questions
unused by v1: 4 coreference, 3 ellipsis, 2 cross-source, 3 topic switches. It is committed before
v2 is written and before any retrieval is run on it. It is never edited after this commit.

**Design (controlled, cheap):**
- Each dialogue's earlier turns are answered once, by the current agent (v1). d01–d18 reuse the
  stored M1 history (free); d19–d30 generate theirs (~16 gpt-4.1-mini turns).
- On identical history, the last turn is rewritten by v1 and by v2. Each rewrite's query is
  retrieved (free) and scored against the gold question (hit@5, MRR), as in M1.
- So only the last-turn rewrite differs. Intermediate rewrites in 3-turn dialogues stay v1.
- Spend cap $0.05 (expected ~$0.025). No answer generation or judging for the last turn.

**H7 (pre-registered):** on d19–d30, v2's dependent hit@5 is at least v1's + 10 points
(9 dependent dialogues, so +1 dialogue = 11 points), and v2 loses no hit@5 on topic switches.
- Adopt v2 as the served default only if H7 holds; otherwise v1 stays.
- d01–d18 (v1 vs v2) is reported, not decisive. The v1 re-run there also shows rewrite noise
  against the stored M1 rewrites.
- With 9 dependent dialogues, a pass is a direction, not significance.

### C2 result (`results/production/C2-contextualize-v2`, spend $0.0182)
| set | dependent hit@5 v1 → v2 | oracle | wins / losses | topic-switch hits lost |
|---|---|---|---|---|
| blind d19–d30 (decides H7) | 67% → 67% (+0) | 67% | 0 / 0 | 0 / 3 |
| d01–d18 (in-sample) | 79% → 86% (+7) | 100% | 1 / 0 (d06: >20 → 5) | 0 / 4 |

**H7 fails.** v2 doesn't beat v1 on the blind set, so **v1 stays the served default**. v2 stays
in the code as `contextualize_prompt="v2"`, off.
- **No room to win on the blind set.** v1 already equals the oracle there on hit@5: every
  dependent miss (d21, d25, d26) is a miss for the dev question itself too. Those are retrieval
  misses, not rewrite misses. v1 and v2 rewrites differ only in small wording changes.
- **In-sample:** v2 fixes d06 by carrying "Tuttle" forward, the case it was written for. It
  doesn't fix d13 or d14: those rewrites already kept every name, so a prompt rule doesn't help.
- **Rewrite noise:** re-running v1 at temperature 0 gives the stored M1 rewrite on 15/18;
  hit@5 is the same on all 18.
- **What the blind set shows:** the remaining gap to the oracle on M1 is mostly retrieval and
  answer wording, not lost entities. A better test of rewriting would need dialogues where v1
  measurably loses the entity, which this blind set didn't produce.

### Web UI (`GET /`)
- **What it is:** one static page in `api/static/index.html`, Tailwind v4 Play CDN, plain JS,
  no build step. It shows a chat with threads and a Pipeline Inspector.
- **API additions (backward compatible):**
  - `/ask` adds `graph_path`, `llm_calls` (tokens, cost, latency per call) and `trace_url`. The
    trace URL is only set for a localhost Langfuse; the project id is looked up once.
  - `/health` adds `tracing`.
  - `GET /` needs no key; the page asks for one if `/ask` returns 401.
- **Checked in the browser pane against the real stack:** Qdrant, gpt-4.1-mini, tracing on,
  spend ≈ $0.0005.
  - Turn 1 ran `retrieve → generate`. The follow-up "What about in the 2017A edition?" ran
    `contextualize` and was searched as "Is Hexer Pips 44 inverted or pips-out in LARC 2017A?".
  - Sources, latency and cost rendered; the trace link opened the right Langfuse trace (8
    observations: contextualize, retrieve, generate…).
  - With the browser's copy cleared, a reload restored both turns from the SQLite checkpoint.
- **Follow-up spend:** C2 $0.0182 + UI check ≈ $0.0005.

## v1.2 (H8) — Pre-retrieval filters routed by Jev (plan, 2026-12-06, before any code or call)

**Context:** Phase 5 S2 measured source/edition filters on these 92 dev questions. With perfect
routing and a hard filter: hit@5 86% → 86%, MRR 0.69 → 0.72 (8 better / 2 worse, p = 0.11). With
an LLM router (79/92 correct): hit@5 78%. Filters weren't adopted. v1.2 tests one new arm only:
**TypeSafe Jev** (`jev-1.14.0` direct, or `typesafe/jev` on Cloudflare), a hosted decision model that
returns per-label probabilities. Arms A (rules) and B (local zero-shot) are skipped by decision.

**Router (prompt v1, fixed now):**
- One Jev call per search query (the rewrite on a follow-up), two `choice` questions:
  - `source`: `rulebook`, `larc`, `wikipedia`, `reddit`, `mixed` (more than one kind, or unclear).
  - `edition`: `none` plus one label per indexed edition: `rulebook:2018`, `rulebook:2020` …
    `rulebook:2026`, `larc:2016B`, `larc:2017A`, `larc:2018B`, `larc:2026-04`. A label maps to
    (source, payload edition), so the 2026 rulebook (`2026`) and the April 2026 LARC (`2026-04`)
    can't be confused.
- **Threshold 0.9, fixed:**
  - Filter by source only if P(top source) ≥ 0.9 and it isn't `mixed`.
  - Filter by edition only if the source filter applies, the top edition label belongs to that
    source, and P(top edition) ≥ 0.9.
  - Otherwise, or if Jev fails or times out (10 s), search unfiltered.
- The filter is applied to both Qdrant sub-searches (dense and BM25) before fusion and rerank.
- No rerank-score fallback: Phase 5 showed top-1 scores can't separate hits from misses.

**Measured on dev v2 (92), retrieval mode, against a same-day C1 run:** hit@5, MRR, ranks
better/worse (sign test), off-source chunks per question in the top 5 (a chunk whose source
type isn't one of the question's gold source types), router agreement with the gold source
type, how often a filter was applied, Jev latency, and cost.

**H8:** Jev routing at 0.9 is adopted as the served default only if **all** of these hold:
- hit@5 ≥ 86.36%;
- MRR ≥ 0.6946 + 0.02 = 0.7146;
- fewer off-source chunks per question in the top 5 than C1.

Otherwise C1 stays the default and `route="jev"` remains an off-by-default toggle.
- **Expected, from Phase 5:** at most about +0.03 MRR with perfect routing. Clearing +0.02 needs
  near-perfect precision on the questions where Jev is confident.
- **Bias:** the threshold and labels are fixed here, before any Jev call; nothing is tuned on dev.
- **Data:** only dev questions are sent to Jev, never the held-out set.
- **Expected spend:** about 92 × ~600 input tokens × $0.042/1M ≈ $0.003.

### v1.2 build (2026-12-06, no Jev call yet)
- **`agent/routing.py`:**
  - `JevClient` for both providers: TypeSafe direct `POST /v1/systemone` with `jev-1.14.0`, or
    Cloudflare `POST …/accounts/{id}/ai/run` with `typesafe/jev`. Cloudflare's `result` envelope
    is unwrapped if present. One retry on 429/5xx; 10 s timeout.
  - `decide()` is the pre-registered rule, and `JevRouter` adds the fallbacks (not configured,
    error → unfiltered) and an optional response cache.
- **Graph:** `route_filters` runs before `retrieve` in the chat, single and retrieval graphs, only
  when `route="jev"`. With `route="off"` the graphs are unchanged (tested). Follow-ups are routed
  on their rewrite.
- **Filter:** `SearchFilter(sources, editions)` goes to both Qdrant sub-searches (and the NumPy
  fallback). An edition is only ever sent together with its source.
- **API / UI:**
  - `/ask` and `/search` add `route`, and `latency.route_ms`; `graph_path` includes
    `route_filters`. Jev's cost is counted in `cost_usd`.
  - The Inspector shows "Filtered by: …" or "No filter", the reason, and the source/edition
    probability bars.
  - Checked in the browser pane: no console errors. The route section was filled with mock
    probabilities, because there are no keys yet.
- **Eval:** `experiments/phases/phase8_agent/c3_route_jev.py` runs C1 and Jev on dev v2 the same day
  and applies H8. It refuses to start without keys, and its budget cap is $0.05.
- **Tests:** 228 pass (20 new in `tests/test_routing.py`).

### C3 result (`results/production/C3-route-jev`, 2026-12-06, spend $0.0039)
TypeSafe direct, served model `jev-1.14.0`, 92 uncached calls, Jev latency p50 209 ms.

| run | hit@5 | MRR | off-source chunks / q in top 5 |
|---|---|---|---|
| C1 (same day; = the stored C1) | 86.36% | 0.6946 | 0.41 |
| Jev ≥ 0.9 | **78.41%** | **0.6477** | **0.55** |

- **H8 fails on all three criteria.** C1 stays the default; `route="jev"` stays an off toggle.
- **Ranks vs C1:** 6 better, 8 worse (p = 0.79). hit@5 lost on 8 (q23, q24, n14, n32, n39, n44,
  n56, n58); gained on 1 (q13: >20 → 3, the same gain perfect routing gave in Phase 5).
- **Routes:** filters applied on 83/92 (72 right source, 11 wrong or multi-source), 23 with an
  edition; 9 unfiltered.
- **The threshold doesn't protect.** All 11 wrong routes had P(source) between 0.93 and 1.00,
  2 of them at 1.00. By band: [0.90, 0.95) 7/10 right, [0.95, 0.99) 14/18, ≥ 0.99 51/55. For
  this label set, Jev's probabilities aren't calibrated against our gold source types.
- **Same confusions as Phase 5's LLM router.** Reddit "community fact" questions about players
  and matches went to Wikipedia (q10, q23, q24, q29, n56, n58). Wikipedia questions about
  formats and rules went to the rulebook (n32, n39 pingpongo, n44). Multi-source questions got
  one source (n30, n62). The labels describe source types the questions don't separate.
  - That's a property of this corpus: the same fact is often in both Reddit and Wikipedia.
    It isn't something a better classifier fixes.
- **When the route is right, filtering helps a little:**
  - On the 69 right-routed questions with evidence: MRR 0.7043 → 0.7197, 6 better / 1 worse
    (n14: 2 → 6, rulebook filter), and off-source chunks 0.22 → 0.00.
  - Edition filters changed 3 ranks, all better (n15 3 → 2, n19 5 → 2, n21 13 → 12).
- **Even perfect precision wouldn't pass H8.** If every wrong route had been unfiltered, hit@5
  would be 86.36% and MRR 0.7068, still below 0.7146. That matches Phase 5's ceiling: at this
  corpus size, source filters are worth about +0.01–0.03 MRR, and the reranker does the rest.

**Decision:** C1 stays the served system. The `route_filters` node, the Jev client and the
Inspector view stay in the code, off by default (`RAG_LAB_SET=route=jev`), for experiments.
Pre-retrieval source routing is closed for this corpus: Phase 5 and v1.2 agree.

### C3b — post-hoc analysis of C3 (2026-12-06, free, no Jev call)
`c3b_route_variants.py` replays dev v2 from C3's saved Jev answers. A cache miss raises, so no
API call is possible. It reproduces C3 exactly: 0 rank mismatches for C1 and for the hard
filter. A first version mis-numbered ranks across lists; it was found and fixed before reading
any numbers. **All variants were chosen after seeing C3**, so these are leads, not results.

| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | hit@5 lost / gained |
|---|---|---|---|---|---|
| C1 | 86.36% | 0.6946 | 0.41 | – | – |
| hard (C3) | 78.41% | 0.6477 | 0.55 | 6 / 8 | 8 lost / q13 |
| **edition only** (filter only when an edition is routed) | 86.36% | 0.6999 | 0.37 | 3 / 0 | – / – |
| structured (only rulebook/LARC routes) | 82.95% | 0.6772 | 0.39 | 5 / 4 | n14, n32, n39, n44 / q13 |
| union (rerank both pools) | 85.23% | 0.6890 | 0.40 | 0 / 3 | n14 / – |
| guard (filtered list only if top-1 score ≥ C1's) | 85.23% | 0.6954 | 0.28 | 2 / 1 | n14 / – |

- **Wrong routes, by question type (11):**
  - Reddit "community fact" questions about players and matches went to Wikipedia (q10, q23,
    q24, q29, n56, n58). Their answers exist only in Reddit (2026 events, fan stats, couples
    trivia).
  - Wikipedia questions about event formats, rules of a specific event, or a variant sport went
    to the rulebook (n32, n39, n44). The answer is in an event article, not the ITTF laws.
  - Multi-source questions were never routed `mixed`: n30 went to the rulebook, n62 to Wikipedia.
  - Jev judges what *kind* of text answers a question, not which source in *this corpus* holds
    it. All 11 wrong routes were at P ≥ 0.93.
- **The one right-source regression (n14):** "maximum weight or size for a bat" was filtered to
  the rulebook with no edition. The pool filled with eight editions' copies of 2.3 THE BALL
  ("weigh 2.7g"), which the reranker prefers, and the racket law fell from 2 to 6. Filtering a
  source with 8 near-identical editions amplifies the reranker's confusion; C1 shows the same
  error, only diluted.
- **The guard:** the filtered top-1 rerank score drops by a median of −3.15 on wrong routes and
  0.00 on right ones. The guard rejects 10 of 11 wrong routes, but also 7 of 72 right ones. Among
  those is q13, whose evidence the filter surfaces at rank 3 with a top-1 score of −1.08: the
  reranker undervalues it.
- **Edition-only never hurt here:** 23 routes, 3 better, 0 worse, MRR +0.005. That's not
  significant, and it's still post-hoc.

## v1.3 (H9) — Edition-only routing + cross-edition dedupe (plan, 2026-12-06, before any code or call)

**What the saved data says (free, before designing):**
- **Edition labels are reliable.** In C3, all 24 questions where Jev's top edition label had
  P ≥ 0.9 were right. That includes q18, which C3 left unfiltered because its source P was 0.76.
- **Source labels confuse Reddit and Wikipedia** (C3b): all 11 wrong routes, at P ≥ 0.93.
- **Rulebook duplication:**
  - 3,171 of 3,726 rulebook chunks share a section header with another edition.
  - 274 of those sections changed wording between editions.
  - 206 sections are split into several chunks within one edition.
- **Word overlap (Jaccard) separates copies from parts:**
  - Different parts of one section in the same edition never reach 0.7 (0 of 9,009 pairs).
  - n14's two copies of "2.3 THE BALL" (2026 vs 2020) overlap at 0.75 despite a wording change.

**v1.3 = route policy v2 + rulebook dedupe** (route prompt v2; Jev `jev-1.14.0`, unchanged):
- **Jev question `source`, for display and logging only (never filters):**
  - Labels: `rulebook`, `larc`, `community_or_encyclopedia`, `mixed`.
  - The `community_or_encyclopedia` description says that player stats, match details and
    analyses, and recent tournament results are found in Reddit posts as well as Wikipedia articles.
  - Reddit and Wikipedia are never filtered against each other, and community/encyclopedia
    questions are left unfiltered. A `source IN [reddit, wikipedia]` filter was considered and
    rejected: it would only remove rulebook/LARC chunks from those questions, for a small gain
    and a nonzero risk.
- **Jev question `edition`:**
  - Labels: `none`, `multiple` (the question names two or more editions, e.g. a comparison),
    and the 12 edition labels as in v1.
  - The instructions say: choose an edition only if the question names it explicitly. A year
    that dates an event, not a rulebook or LARC edition, is `none`.
- **Filter rule (threshold 0.9, fixed):**
  - If the top edition label is a specific edition with P ≥ 0.9 → hard filter: that label's
    source + edition.
  - Otherwise (`none`, `multiple`, below threshold, Jev error) → no filter.
- **Dedupe rule:**
  - Applied only when P(`none`) ≥ 0.9, i.e. the question confidently names no edition.
  - On the reranked list (the 50 the reranker scores), two rulebook chunks from different
    editions are copies if they have the same section header (minus the document title) **and**
    word-set Jaccard ≥ 0.7.
  - Only the highest-scoring copy is kept, so no chunk ever moves down. Then the top k is cut.
  - Never with `multiple` or a named edition, so version comparisons keep both editions' text.
- `route="off"` stays the served default until H9 decides.

**Step 1 — diagnostic on dev v2 (92), not the gate.** Same-day C1 vs v1.3, plus two ablations:
routing without dedupe, and C1 + dedupe (using the same Jev answers). Expected per question:
- q23, q24, n56, n58, n32, n39, n44 return to their C1 ranks (no filter on them now);
- n14 returns to the top 5 through dedupe (predicted, not certain);
- the edition gains n15, n19, n21 stay;
- **q13's gain is expected to be lost**: it came from a rulebook filter with no edition;
- no other question loses its evidence from the top 5.

A new failure here may be fixed, because dev is diagnostic. Any change is logged before Step 2.

**Step 2 — the H9 gate, on a new blind set (`eval/blind_v3/`).**
- **Build:** written after v1.3 is frozen, with the same procedure as the held-out set:
  - `eval/holdout/sample.py`, new seed 20261206, excluding the documents of dev v1, dev v2 and
    the test set;
  - written by a separate agent that sees only the sample (and the corpus, to verify facts):
    never LAB_NOTES, results, code, dev or test;
  - `check_gold` must pass; the file's sha256 is committed before any run on it.
- **Use:** run once, retrieval mode, same-day C1 vs v1.3. The held-out test set is not touched.
- **H9 (all must hold to adopt v1.3 as the served default):**
  1. **zero regressions:** no question with evidence in C1's top 5 loses it;
  2. ranks: questions ranked worse ≤ questions ranked better;
  3. MRR ≥ C1;
  4. off-source chunks per question in the top 5 ≤ C1;
  5. at least one strict improvement: MRR > C1 or off-source < C1. Without a gain, adding a
     third-party call (~200 ms, questions sent to TypeSafe) isn't worth it.
  - Otherwise C1 stays and v1.3 stays a toggle.
- **Reported, not gating:** the ablations, Jev latency and cost, and how often each rule fired.
- **Spend:** about 92 + ~50 Jev calls ≈ $0.01; cap $0.05.
- **Power:** with ~50 questions and small expected effects, this is a non-inferiority decision
  ("never hurts, sometimes helps"), not a significance test.

### H9 amended (2026-12-06, before any v1.3 code or call; supersedes the routing part above)
Decided with the user: Jev stays an **active four-source router**. v1.3 tests whether
**corpus-aware label descriptions** fix its source confusions, together with the rulebook dedupe.

**Route prompt v2, `source` question:**
- `rulebook`: strictly the official ITTF laws of table tennis and equipment regulations (ball,
  table, racket specs, service rules, scoring, umpiring). It excludes specific tournament
  formats, qualification rules for a given championship, and casual or variant games (e.g.
  pingpongo).
- `larc`: strictly the ITTF List of Authorised Racket Coverings (approval status, brand and model
  names, approval codes, validity dates).
- `reddit`: player statistics, specific match details and scores, recent tournament results
  (especially 2024–2026), fan trivia, equipment recommendations, community discussion.
- `wikipedia`: player biographies, historical overviews of table tennis, variant sports, and
  tournament overview pages, including event formats and qualification structures.
- `mixed`: needs facts from more than one source.

**Route prompt v2, `edition` question:** `none`, `multiple` (names two or more editions), and the
12 edition labels. The instructions say: an edition only if named explicitly; a year that dates
an event is `none`.

**Policy v2 (threshold 0.9, fixed):**
1. If the top edition label is a specific edition with P ≥ 0.9 → filter by that label's source
   + edition. The edition label wins over the source answer: in C3 these were 24/24 right.
2. Otherwise, if the top source isn't `mixed` and P ≥ 0.9 → filter by source only.
   `multiple` never adds an edition filter.
3. Otherwise → no filter.
4. **Dedupe** when P(`none`) ≥ 0.9, as registered above: same section header (minus the document
   title) + word Jaccard ≥ 0.7, applied to the reranked list, keeping the highest-scoring copy.

**Bias, stated plainly:** these descriptions were written from C3's dev failures (pingpongo,
qualification formats, 2024–2026 results, match details). Step 1 on dev is therefore partly
in-sample by construction and can't show they generalize. Only the blind set (Step 2) can.

**Step 1 (dev, diagnostic) reports:**
- Jev source accuracy against the gold source type (multi-source gold = `mixed`), for v1 (C3)
  and v2.
- Filter precision.
- hit@5, MRR, off-source, better/worse and hit@5 lost/gained against same-day C1, for: v1.3,
  v1.3 without dedupe, and C1 + dedupe.
- The named questions (q23, q24, n14, n32, n39, n44, n56, n58, n15, n19, n21, q13) one by one.

We review Step 1 together before Step 2. **The H9 gate criteria for Step 2 are unchanged.**

### C4 / H9 Step 1 — v1.3 on dev v2 (diagnostic, 2026-12-06)
Run `results/production/C4-step1-dev/` (script `phase8_agent/c4_route_v13.py`). 92 Jev calls,
**$0.00419**. Partly in-sample by construction (the v2 descriptions were written from C3's dev failures).

| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | hit@5 lost | hit@5 gained |
|---|---|---|---|---|---|---|
| C1 | 86.36% | 0.6946 | 0.41 | – | – | – |
| v1.3 (filter + dedupe) | 85.23% | 0.6905 | 0.26 | 7 / 4 (p=0.55) | q23, n04, n16 | q13, n09 |
| v1.3 without dedupe | 82.95% | 0.6829 | 0.26 | 5 / 4 (p=1.00) | q23, n04, n14, n16 | q13 |
| C1 + dedupe | 87.50% | 0.6984 | 0.50 | 2 / 0 (p=0.50) | – | n09 |

**Jev source accuracy** against the gold type (multi-source = `mixed`): prompt v1 77/92 → v2 80/92.
**Filters applied** 67/92: 64 right, 3 wrong (P = 0.91, 0.95, 0.99). 20 carried an edition, and
all 20 were right. Dedupe ran on 63 questions.

**What v2 fixed:** 7 of C3's 11 wrong routes. n32, n39 and q24 dropped below 0.9, so no filter was
applied and each is back at its C1 rank. n44, n56 and n58 now route to the right source.
**What it didn't fix, or broke:**
- **q23** (Fan Zhendong's World Cup titles by 2020, gold reddit): still `wikipedia`, now at 0.91
  instead of 1.00. Evidence falls out of the top 20.
- **n04** (World Championships entry limit per association, gold rulebook): **new error, caused by
  v2's wording.** "Excludes qualification rules for a given championship" sent it to `wikipedia`
  at 0.95, but the entry limit is in the ITTF regulations.
- **n16** (Corbillon Cup, gold rulebook): `wikipedia` 0.87 → 0.99. It moved from below the
  threshold to a confident wrong filter.

So the 3 wrong filters are exactly the 3 hit@5 losses. The errors are still highly confident;
the threshold can't tell them apart from the 64 right ones.

**Dedupe works and is safe on dev:** n14 6 → 3 under the filter, n01 4 → 2, n09 6 → 4. On its own
(C1 + dedupe): 2 better, 0 worse, no losses. Its off-source rises 0.41 → 0.50, because removing
duplicate rulebook copies lets other chunks into the top 5. n09's gold is rulebook, so those
fillers count as off-source even when they're harmless.

**Against the H9 gate criteria (applied to dev for information only; the gate is Step 2):**
v1.3 would fail criterion 1 (3 regressions) and criterion 3 (MRR 0.6905 < 0.6946). It passes
2 (7 better ≥ 4 worse), 4 and 5 (off-source 0.26 < 0.41). C1 + dedupe passes 1, 2, 3 and 5,
but fails 4 (0.50 > 0.41).

**Parity 85/92, explained:** in all 7 mismatches the first-evidence rank is the same, and the
lists differ only in their tails. The Qdrant first-stage pool isn't deterministic between two
identical calls; boundary ties in the server-side RRF reorder. This also happens with no filter
(n06, a C1-path question). So it is a pre-existing property of first-stage retrieval, not a
routing bug. Recorded as a caveat for every replayed comparison.

**Open for review with the user (before Step 2):** freezing v1.3 as is would very likely fail the
gate on criterion 1. The descriptions caused one new confident error (n04) and made another
confident (n16). Any edit now would also be tuned on dev.

### C4b — soft routing (Option A), offline replay on dev v2 (2026-12-06, $0)
Run `results/production/C4b-soft-route/` (script `phase8_agent/c4b_soft_route.py`). It replays C4's
saved Jev v2 answers with no API calls. Post-hoc on dev, so it picks a candidate, not evidence.

**Policy tested (as proposed by the user):**
- A confident edition (P ≥ 0.9) keeps the hard source + edition filter.
- A confident source with no edition **boosts** that source instead of filtering, by ×1.10,
  ×1.15 or ×1.25.
- Dedupe when P(`none`) ≥ 0.9.
- **`rrf_x*` (the requested variant):** the boost multiplies the RRF score before the top-50 cut,
  and the reranker then runs unboosted.
- **`rerank_x*` (an extra, beyond the request):** the boost multiplies sigmoid(cross-encoder
  logit) after reranking.
- **`edition_dedupe` (control):** the edition filter and dedupe with no source boost, to separate
  the effect of the boost from the edition filter.

| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | vs C1+dedupe | hit@5 lost | hit@5 gained |
|---|---|---|---|---|---|---|---|
| C1 | 86.36% | 0.6946 | 0.41 | – | 0 / 2 | – | – |
| C1 + dedupe | 87.50% | 0.6984 | 0.50 | 2 / 0 | – | – | n09 |
| v1.3 (hard filter) | 85.23% | 0.6905 | 0.26 | 7 / 4 | 5 / 4 | q23, n04, n16 | q13, n09 |
| **edition + dedupe** | 87.50% | **0.7037** | 0.47 | **5 / 0** (p=0.06) | 3 / 0 | – | n09 |
| rrf ×1.10 | 87.50% | 0.7037 | 0.46 | 5 / 0 | 3 / 0 | – | n09 |
| rrf ×1.15 / ×1.25 | 87.50% | 0.7018 | 0.46 | 5 / 1 | 3 / 1 | – | n09 |
| rerank ×1.10 | 87.50% | 0.7032 | **0.40** | 6 / 2 | 4 / 2 | – | n09 |
| rerank ×1.15 | 86.36% | 0.7003 | 0.42 | 6 / 2 | 4 / 2 | n16 | n09 |
| rerank ×1.25 | 85.23% | 0.6943 | 0.43 | 6 / 3 | 4 / 3 | q23, n16 | n09 |

**Watched questions (first evidence rank):**

| id | C1 | C1+dedupe | v1.3 | edition+dedupe | rrf ×1.10 | rerank ×1.10 |
|---|---|---|---|---|---|---|
| q23 | 2 | 2 | >20 | 2 | 2 | 4 |
| n04 | 1 | 1 | >20 | 1 | 1 | 1 |
| n16 | 2 | 2 | >20 | 2 | 2 | 5 |
| n14 | 2 | 2 | 3 | 2 | 2 (3 at ×1.15+) | 2 |
| q13 | >20 | >20 | 2 | >20 | >20 | >20 |
| n09 | 6 | 4 | 4 | 4 | 4 | 4 |

**Findings:**
1. **The RRF boost is close to inert.**
   - It changes the reranker's pool on about 30 of 47 questions, but at ×1.10 it changes no
     first-evidence rank. Each change swaps 1–3 chunks at the cut, and the reranker ranks those
     low.
   - At ×1.15 and above, it costs n14 one rank.
   - The RRF variants owe all their gain over C1 + dedupe to the **edition hard filter**
     (n15 3 → 2, n19 5 → 2, n21 13 → 12).
2. **Soft routing rescues q23, n04 and n16.** Their evidence stays at C1's rank.
   - The price: q13 goes back to >20. Only the hard rulebook filter found it, because its
     evidence sits outside C1's top-50 pool.
   - n09 is kept by dedupe.
3. **The rerank boost** pulls more of the routed source into the top 5, so off-source drops to
   0.40. But a misrouted question pays at once:
   - at ×1.10, q23 2 → 4 and n16 2 → 5, both still in the top 5;
   - at ×1.15, n16 drops out of the top 5.
   - It is fragile, and each misroute moves evidence down.
4. **Against the unchanged H9 gate (dev only):**
   - **edition + dedupe** (= rrf ×1.10) passes rules 1, 2, 3 and 5, but **fails rule 4**:
     off-source 0.47 vs 0.41.
     - The cause is dedupe. Collapsed rulebook copies make room for chunks from outside the
       gold source.
     - Rule 4 counts those as harm, even though they replace duplicates.
   - **rerank ×1.10** passes all five on dev, but only by margins that a single misroute closes.
5. **Caveat:** the RRF pools come from a fused query with a higher limit. Their top 50 matches
   C1's pool as a set in 77 of 92 questions; the rest differ at the cut by RRF ties (see C4).
   This tie noise moved n14 between rank 2 and 3 across two identical runs of rrf ×1.10.

**Decision needed before Step 2 (with the user):**
- Which policy to freeze.
- Whether rule 4 stays as written. Any change to it would be made after seeing dev, and must be
  stated as such.

### H9 locked for Step 2 (2026-12-06, decided with the user before the blind set exists)
**Frozen v1.3 = Jev prompt v2 + policy `edition` + rulebook dedupe** (`route="jev"`,
`route_prompt="v2"`, `route_policy="edition"`, threshold 0.9).
- A confident edition label (P ≥ 0.9) → hard filter source + edition. `multiple` → no filter.
- The source label is **advisory only**: it is shown in the route block and logged, and never
  filters or boosts.
- Dedupe (same section key + Jaccard ≥ 0.7, cross-edition) when P(`none`) ≥ 0.9.
- **Why this policy:** in C4b on dev it was 5 better / 0 worse with no hit@5 loss. Every source
  filter or boost tested either lost misrouted questions or did nothing. The ×1.10 RRF boost gave
  identical results, so it is dropped as dead weight.

**Gate rule 4: transparent amendment (post-hoc, made after seeing dev C4/C4b):**
- *Original:* off-source chunks per question in the top 5 ≤ C1.
- *Amended:* off-source chunks per question in the top 5 ≤ **same-day C1 + dedupe**.
- *Reason:*
  - Dedupe removes duplicate copies of the same rulebook law. The freed top-5 slots go to the
    next-best chunks, which often come from another source. The original rule counts that as
    harm, even when the duplicates carried no new evidence.
  - On dev, dedupe alone was 2 better / 0 worse with no hit@5 loss, while its off-source went
    0.41 → 0.50.
  - The amended rule still forbids routing from adding off-source chunks beyond what dedupe adds.
- *Disclosure:* this rule was changed after seeing that the chosen policy would fail the original
  (0.47 > 0.41 on dev). Step 2 reports the verdict under **both** rule 4s. If v1.3 passes only
  the amended rule, that is stated in the verdict.

Rules 1, 2, 3 and 5 are unchanged, and all are measured against same-day C1:
- 1: zero hit@5 regressions.
- 2: worse ≤ better.
- 3: MRR ≥ C1.
- 5: MRR > C1 or off-source < C1.

**Step 2 procedure** (as pre-registered):
- `eval/blind_v3/` is sampled with seed 20261206, excluding the documents of dev v1, dev v2 and
  the test set.
- A separate agent writes the questions. It sees only the sample and the corpus.
- `check_gold` must pass, and the sha256 is committed before the single run.
- The held-out test set is not touched.

### C5 / H9 Step 2: the gate on blind_v3 (2026-12-06, run once)
Run `results/production/C5-h9-gate/`, blind_v3 sha256 `da59027e9ac9`. 52 questions, 50 with
evidence. Jev spend **$0.00237**, median latency 201 ms. Frozen v1.3 = prompt v2 + policy `edition`
+ dedupe, vs same-day C1. Both are real searches.

| variant | hit@5 | MRR | off-source / q | better / worse vs C1 | hit@5 lost | hit@5 gained |
|---|---|---|---|---|---|---|
| C1 | 82.00% | 0.6522 | 0.56 | – | – | – |
| **v1.3 (gated)** | 82.00% | 0.6531 | 0.60 | 1 / 1 | – | – |
| C1 + dedupe (replay) | 82.00% | 0.6531 | 0.63 | 1 / 0 | – | – |
| edition, no dedupe (replay) | 82.00% | 0.6522 | 0.52 | 0 / 0 | – | – |
| v2 hard source filter (replay, rejected on dev) | 84.00% | 0.6936 | 0.12 | 4 / 1 | – | b04 |

**Gate:**
- Rules 1, 2, 3, 5 and amended rule 4 pass.
- The original rule 4 fails (0.60 vs 0.56).
- **Verdict: PASS, only under the post-hoc amended rule 4.**

**What the pass is worth, plainly: next to nothing.**
- **The gain is one question.** MRR is +0.0009 from b07 (10 → 7, outside the top 5 either way,
  via dedupe). The one "worse" is b37 (19 → 20, at the bottom of the top 20).
- **No hit@5 change at all.**
- **The edition filter fired on only 2 of 52 questions and changed neither.** The blind writers
  rarely named an edition.
- So on this set, v1.3 equals C1 + dedupe, at the price of a ~200 ms third-party call that sends
  every question to TypeSafe.
- Rule 5's "strict improvement" is met by 0.0009 MRR, which is not the gain it was written to
  demand.

**The policy we rejected did best here.**
- The v2 hard source filter: hit@5 84%, MRR 0.6936, off-source 0.12, 4 better / 1 worse, no loss.
  Jev's source label was right whenever it was confident on this set. The dev failures (q23, n04,
  n16) were the kind of questions this set happens not to contain.
- This is **not** grounds to switch. Choosing it now would be choosing on the blind set, which is
  then spent.
- It is a real signal that the C4b choice traded expected gains for safety. A future test of
  source filtering needs a new blind set.

**Status:** `route="off"` stays the served default until the user decides whether to adopt v1.3,
given a formal pass with no practical gain. blind_v3 is now spent.

### H9 final decision (2026-12-06, with the user): route off, dedupe on, Jev selectable
**Served default: C1 + dedupe (`dedupe="auto"`, `route="off"`).** This is a latency-vs-gain call:
- On blind_v3, v1.3 with Jev matched C1 + dedupe on every metric, except one rank (b37 19 → 20).
- So the ~200 ms TypeSafe call (median 201 ms, every question sent to a third party) buys nothing
  that dedupe alone doesn't deliver.
- A formal gate pass (under an amended rule) is not a reason to keep a network hop on the hot path.

**Dedupe without Jev.** `dedupe="auto"` runs on every query unless it names an edition, a year or a
version change (`dedupe.names_edition`). Those are the cases where the reader may want one
specific copy, or two copies side by side. It needs no API call, and the reranker scores the
whole pool anyway, so it adds no latency.

C6 (`results/production/C6-dedupe-default/`, dev v2, free, real served searches; measured after the
decision as a check):

| arm | hit@5 | MRR | off-source / q | better / worse | changed |
|---|---|---|---|---|---|
| C1 (dedupe off) | 86.36% | 0.6946 | 0.41 | – | – |
| **served: dedupe auto** | 87.50% | 0.6984 | 0.50 | 2 / 0 | n01 4 → 2, n09 6 → 4 (hit@5 gained) |

It fires on 49 of 92 questions and matches the Jev-gated C1 + dedupe of C4b exactly.

**Jev stays wired and selectable.**
- `/search` and `/ask` take `"route": "off" | "jev"` per request. `"jev"` uses prompt v2 + policy
  `edition`.
- The API builds the router at startup (`route_selectable=True`), and `/health` reports
  `routing.selectable`.
- The web UI has a toggle in the composer, and the Pipeline Inspector shows the route block and the
  dedupe line.
- A server without the router answers `400 route_unavailable`.

**H9, closed:**
- Corpus-aware labels improved Jev (77 → 80 / 92).
- Hard source filtering stayed unsafe on dev (3 confident misroutes).
- The safe policy (edition filter + dedupe) passed the blind gate only under the amended rule 4,
  and with ~0 gain.
- The durable win from v1.3 is the **rulebook dedupe**, now on by default.
- An open lead for a future phase, needing a new blind set: on blind_v3 the replayed hard source
  filter did best (MRR 0.6936 vs 0.6522).
