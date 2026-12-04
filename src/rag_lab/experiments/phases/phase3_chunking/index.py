"""Build, load and inspect Phase 3 indexes. One folder per chunking variant (config.variant).

  uv run python -m rag_lab.experiments.phases.phase3_chunking.index                          # default variant
  uv run python -m rag_lab.experiments.phases.phase3_chunking.index --set larc=suppliers     # another variant
  uv run python -m rag_lab.experiments.phases.phase3_chunking.index --report rulebook:2026   # inspect one doc, build nothing

Embeddings come from the shared cache, keyed by the exact embedded text (header + body):
a variant that changes only LARC re-embeds only LARC chunks.

Output in data/indexes/phase3_chunking/<variant>/:
  chunks.jsonl        one chunk per line; metadata holds header / display / kind
  embeddings.npy      float32 [n_chunks, dim], same order
  bm25_<analyzer>/    BM25 over the same embedded texts
  manifest.json       config, corpus fingerprint, counts, per-source chunker stats, timings
"""

import argparse
import json
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

import numpy as np

from rag_lab.core.paths import DOCS_PATH
from rag_lab.core.corpus import corpus_fingerprint, iter_documents
from rag_lab.core.embeddings import EmbeddingCache, Embedder
from rag_lab.core.types import Chunk
from rag_lab.core.config import apply_overrides
from rag_lab.experiments.phases.phase3_chunking.bm25 import BM25Index
from rag_lab.experiments.phases.phase3_chunking.config import Phase3Config
from rag_lab.experiments.phases.phase3_chunking.retrieval import DenseIndex
from rag_lab.experiments.phases.phase3_chunking.structure import chunk_doc, embed_text


def load_tokenizer(model_name: str):
    from transformers import AutoTokenizer
    from transformers.utils import logging as hf_logging

    hf_logging.set_verbosity_error()
    return AutoTokenizer.from_pretrained(model_name)


def build(cfg: Phase3Config) -> dict:
    t_start = time.monotonic()
    tokenizer = load_tokenizer(cfg.embed_model)
    chunks: list[Chunk] = []
    stats = defaultdict(dict)
    t0 = time.monotonic()
    n_docs = 0
    for doc in iter_documents(DOCS_PATH):
        cs, st = chunk_doc(doc, cfg, tokenizer)
        chunks += cs
        n_docs += 1
        if st:
            stats[doc["source"]][doc["doc_id"]] = {k: v for k, v in st.items() if k != "chapters_from_contents"}
    t_chunk = time.monotonic() - t0
    texts = [embed_text(c) for c in chunks]
    lengths = [len(ids) for ids in tokenizer(texts, add_special_tokens=True)["input_ids"]]
    over = sum(n > 512 for n in lengths)
    by_source = Counter(c.source for c in chunks)
    by_kind = Counter(c.metadata.get("kind") for c in chunks)
    print(f"{cfg.variant}: {n_docs:,} docs -> {len(chunks):,} chunks in {t_chunk:.0f}s  {dict(by_source)}  {dict(by_kind)}")
    print(f"embedded texts over the 512-token model limit: {over}")

    t0 = time.monotonic()
    vecs = Embedder(cfg.embed_model, cache=EmbeddingCache()).embed_passages(texts, show_progress=True)
    t_embed = time.monotonic() - t0
    t0 = time.monotonic()
    bm25 = BM25Index.build(texts, analyzer=cfg.analyzer, k1=cfg.bm25_k1, b=cfg.bm25_b)
    t_bm25 = time.monotonic() - t0

    out = cfg.index_dir
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "chunks.jsonl", "w") as f:
        f.writelines(json.dumps(c.to_dict(), ensure_ascii=False) + "\n" for c in chunks)
    np.save(out / "embeddings.npy", vecs)
    bm25.save(out / f"bm25_{cfg.analyzer}")
    tok = np.array([c.n_tokens + c.metadata.get("header_tokens", 0) for c in chunks])
    manifest = {
        "index": f"{cfg.name}/{cfg.variant}",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": cfg.to_dict(),
        "corpus_fingerprint": corpus_fingerprint(DOCS_PATH),
        "n_docs": n_docs, "n_chunks": len(chunks),
        "chunks_by_source": dict(by_source), "chunks_by_kind": dict(by_kind),
        "tokens_per_chunk": {s: round(float(tok[[c.source == s for c in chunks]].mean()), 1) for s in by_source},
        "embedded_over_model_limit": over,
        "bm25": {"analyzer": cfg.analyzer, "k1": cfg.bm25_k1, "b": cfg.bm25_b, "vocab_size": len(bm25.vocab)},
        "chunker_stats": stats,
        "seconds": {"chunking": round(t_chunk, 1), "embedding": round(t_embed, 1), "bm25": round(t_bm25, 1),
                    "total": round(time.monotonic() - t_start, 1)},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"index written to {out}  ({manifest['seconds']})")
    return manifest


def load(cfg: Phase3Config):
    """(DenseIndex, BM25Index, manifest) for the config's variant."""
    out = cfg.index_dir
    if not (out / "manifest.json").exists():
        sets = " ".join(f"--set {k}={v}" for k, v in cfg.to_dict().items()
                        if k in ("headers", "rulebook", "larc", "reddit", "wikipedia", "max_tokens")
                        and v != getattr(Phase3Config(), k))
        raise SystemExit(f"no index for variant {cfg.variant}; build it with "
                         f"`uv run python -m rag_lab.experiments.phases.phase3_chunking.index {sets}`".rstrip())
    manifest = json.loads((out / "manifest.json").read_text())
    built = manifest["bm25"]
    if (built["analyzer"], built["k1"], built["b"]) != (cfg.analyzer, cfg.bm25_k1, cfg.bm25_b):
        raise SystemExit(f"index has BM25 {built}; config asks for {cfg.analyzer}, k1={cfg.bm25_k1}, b={cfg.bm25_b}")
    current = corpus_fingerprint(DOCS_PATH)
    if manifest["corpus_fingerprint"] != current:
        print(f"WARNING: index built on corpus {manifest['corpus_fingerprint']}, current corpus is {current}.")
    chunks = [Chunk(**json.loads(line)) for line in open(out / "chunks.jsonl")]
    dense = DenseIndex(np.load(out / "embeddings.npy"), chunks)
    return dense, BM25Index.load(out / f"bm25_{cfg.analyzer}"), manifest


# ------------------------------------------------------------------ inspection

def report(cfg: Phase3Config, doc_id: str, width: int = 70) -> str:
    """Every chunk of one document: tokens, pages, header, first words. For eyeballing a chunker."""
    doc = next((d for d in iter_documents(DOCS_PATH) if d["doc_id"] == doc_id), None)
    if doc is None:
        raise SystemExit(f"no document {doc_id!r}")
    tokenizer = load_tokenizer(cfg.embed_model)
    chunks, stats = chunk_doc(doc, cfg, tokenizer)
    text = doc["text"]
    covered = np.zeros(len(text), bool)
    for c in chunks:
        covered[c.char_start:c.char_end] = True
    nonspace = np.array([not ch.isspace() for ch in text])
    tok = [c.n_tokens for c in chunks]
    lines = [f"# {doc_id} chunked as {getattr(cfg, doc['source'])} ({cfg.variant})", "",
             f"{len(chunks)} chunks; text tokens min {min(tok)} / median {int(np.median(tok))} / max {max(tok)}; "
             f"non-space characters covered: {covered[nonspace].mean():.1%}"]
    for k, v in stats.items():
        if k == "dropped":
            lines.append("dropped ranges: " + "; ".join(f"{d['chars']:,} chars at {d['start']:,} "
                                                       f"(starts {d['starts_with']!r})" for d in v))
        elif k == "chapters_from_contents":
            lines.append(f"chapters read from the contents list ({len(v)}): " + " | ".join(v))
        else:
            lines.append(f"{k}: {v}")
    lines += ["", "| # | tok | pages | header (after the book name) | starts with |", "|---|---|---|---|---|"]
    for i, c in enumerate(chunks):
        m = c.metadata
        hdr = m.get("header", "").split(" › ", 1)[-1]
        if m.get("merged"):
            hdr += f"  [merged: {' + '.join(m['merged'])}]"
        pages = f"{m.get('page_start', '')}-{m.get('page_end', '')}" if "page_start" in m else ""
        start = (m.get("display") or c.text)[:width].replace("\n", " ⏎ ").replace("|", "/")
        lines.append(f"| {i} | {c.n_tokens} | {pages} | {hdr.replace('|', '/')} | {start} |")
    return "\n".join(lines) + "\n"


def config_from_args(sets: list[str]) -> Phase3Config:
    pairs = dict(s.split("=", 1) for s in sets)
    return apply_overrides(Phase3Config(), pairs) if pairs else Phase3Config()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="config override (repeatable)")
    ap.add_argument("--report", metavar="DOC_ID", help="print the chunks of one document and exit")
    ap.add_argument("--out", help="with --report: also write the report to this file")
    args = ap.parse_args()
    cfg = config_from_args(args.set)
    if args.report:
        text = report(cfg, args.report)
        if args.out:
            with open(args.out, "w") as f:
                f.write(text)
        print(text)
    else:
        build(cfg)


if __name__ == "__main__":
    main()
