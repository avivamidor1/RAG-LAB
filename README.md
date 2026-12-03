# rag-lab — a table tennis RAG system, built to learn RAG

See [ROADMAP.md](ROADMAP.md) for the learning plan and [LAB_NOTES.md](LAB_NOTES.md)
for findings and decisions, phase by phase.

## Corpus

| Source | What | How we get it |
|---|---|---|
| `rulebook` | ITTF Handbook / Statutes, editions 2018, 2020–2026 | Official ITTF document server, older years from a mirror |
| `larc` | List of Authorised Racket Coverings, 4 editions | PDFs republished by national federations |
| `wikipedia` | ~2,500 articles in the "Table tennis" category tree (depth 3) | PetScan for titles + MediaWiki API for wikitext |
| `reddit` | r/tabletennis posts (2011→) and comments (2022→) | Arctic Shift archive API |

## Rebuild the corpus

```bash
uv sync
uv run python -m rag_lab.ingest.download_pdfs
uv run python -m rag_lab.ingest.wikipedia --depth 3
uv run python -m rag_lab.ingest.reddit posts
uv run python -m rag_lab.ingest.reddit comments --after 2022-01-01
uv run python -m rag_lab.ingest.normalize
uv run python -m rag_lab.explore
uv run python -m rag_lab.eval.check_gold
```

All downloaders are resumable: re-run them after an interruption and they continue.
`data/` is git-ignored; raw files live in `data/raw/`, the unified corpus in
`data/processed/documents.jsonl`.

## Document format

Every line of `documents.jsonl`:

```json
{"doc_id": "rulebook:2025", "source": "rulebook", "title": "...", "url": "...",
 "text": "...", "metadata": {"year": 2025, "page_starts": [0, 1834, ...], "...": "..."}}
```

One document = one thing a person would cite (a rulebook edition, an article, a
Reddit thread). Chunking happens later, so we can compare chunking strategies on
the same input.

## Code layout

```
src/rag_lab/
  ingest/            Phase 0: download + normalize the corpus
  common/            shared by every phase (never phase-specific)
    config.py        paths
    corpus.py        read documents.jsonl, corpus fingerprint
    embeddings.py    local embedder + sqlite cache keyed by (model, text)
    llm.py           OpenAI client (key from OPENAI_API_KEY / .env), cost log, FakeLLM
    types.py         Chunk, RetrievedChunk, Answer, Pipeline interface
  phases/            one complete pipeline per phase
    phase1_baseline/ config · chunking · index · retrieval · generation · pipeline
    phase2_hybrid/   config · bm25 · fusion · index · retrieval · generation · pipeline
    phase3_chunking/ config · structure (per-source chunkers + headers) · windows · index · ... · pipeline
  eval/              shared harness: the same ruler for every phase
    metrics.py       evidence/doc hit rate, recall, MRR, tokens in top 5, front-page slots
    judge.py         LLM judge (gpt-4.1 + deterministic rules): correctness, faithfulness, citations
    run_eval.py      runs any phase, writes results/<phase>/<run>/
    rejudge.py       re-grades a saved run with another judge; agreement vs hand grades
    compare.py       retrieval runs side by side, per question (wins/losses, top-k crossings)
    check_gold.py    verifies the eval set against the corpus
eval/                questions (v0, v1) + build script
tests/               unit tests: uv run pytest
```

Each new phase starts as a copy of the previous phase's folder and registers in
`phases/__init__.py`. To see exactly what a strategy changed:

```bash
diff -ru src/rag_lab/phases/phase1_baseline src/rag_lab/phases/phase3_chunking
```

## Phase 1 — run it

```bash
uv run pytest                                                   # 42 unit tests, <1 s
cp .env.example .env                                            # then add OPENAI_API_KEY
uv run python -m rag_lab.phases.phase1_baseline.index           # full index, ~12-15 min
uv run python -m rag_lab.eval.run_eval --phase phase1_baseline --mode retrieval
uv run python -m rag_lab.eval.run_eval --phase phase1_baseline --mode full --runs 1
```

Cheaper checks while developing: `index --smoke 300` (gold docs + 300 random docs,
~30 s; numbers are inflated, plumbing only) and `run_eval ... --fake-llm` (whole
pipeline offline, $0).

## Phase 3 — structure-aware chunking

Rulebooks split at section titles, one chunk per LARC row, and a contextual header on
every chunk (book › chapter › section, LARC edition › supplier). Answer score: 72% → 82%.
See LAB_NOTES "Phase 3".

```bash
uv run python -m rag_lab.phases.phase3_chunking.index                        # winner (E2a), ~13 min cold
uv run python -m rag_lab.phases.phase3_chunking.index --report rulebook:2026 # eyeball one doc's chunks
uv run python -m rag_lab.phases.phase3_chunking.index --set larc=suppliers   # another variant: own index folder
uv run python -m rag_lab.eval.run_eval --phase phase3_chunking --mode retrieval --set larc=suppliers
uv run python -m rag_lab.eval.compare results/phase2_hybrid/E0-phase2-rrf-simple results/phase3_chunking/<run>
```

Variant knobs: `rulebook=windows|sections`, `larc=windows|rows|suppliers`,
`reddit=windows|comments`, `wikipedia=windows|clean`, `headers`, `max_tokens`.
The embedding cache is keyed by the embedded text, so a variant only re-embeds what it changes.
