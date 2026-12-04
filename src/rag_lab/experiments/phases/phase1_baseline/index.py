"""Build and load the Phase 1 index.

  uv run python -m rag_lab.experiments.phases.phase1_baseline.index            # full corpus (~12 min)
  uv run python -m rag_lab.experiments.phases.phase1_baseline.index --smoke 300  # eval gold docs + 300 random docs

Output in data/indexes/<name>/:
  chunks.jsonl     one chunk per line (text + offsets + metadata)
  embeddings.npy   float32 [n_chunks, dim], L2-normalised, same order as chunks.jsonl
  manifest.json    config, corpus fingerprint, counts, timings: what this index *is*
"""

import argparse
import json
import random
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from rag_lab.core.paths import DEFAULT_QUESTIONS, DOCS_PATH, INDEX_ROOT
from rag_lab.core.corpus import corpus_fingerprint, iter_documents
from rag_lab.core.embeddings import EmbeddingCache, Embedder
from rag_lab.core.types import Chunk
from rag_lab.experiments.phases.phase1_baseline.chunking import chunk_document
from rag_lab.experiments.phases.phase1_baseline.config import Phase1Config
from rag_lab.experiments.phases.phase1_baseline.retrieval import DenseIndex


def load_tokenizer(model_name: str):
    """A separate tokenizer instance for chunking (the embedder's own one truncates)."""
    from transformers import AutoTokenizer
    from transformers.utils import logging as hf_logging

    hf_logging.set_verbosity_error()  # silences "sequence longer than 512" warnings on whole docs
    return AutoTokenizer.from_pretrained(model_name)


def select_documents(smoke: int | None, seed: int = 0) -> list[dict]:
    docs = list(iter_documents(DOCS_PATH))
    if not smoke:
        return docs
    gold = {s for line in open(DEFAULT_QUESTIONS) for s in json.loads(line)["sources"]}
    keep = [d for d in docs if d["doc_id"] in gold]
    rest = [d for d in docs if d["doc_id"] not in gold]
    return keep + random.Random(seed).sample(rest, min(smoke, len(rest)))


def build(cfg: Phase1Config, out_dir: Path, smoke: int | None = None) -> dict:
    t_start = time.monotonic()
    docs = select_documents(smoke)
    tokenizer = load_tokenizer(cfg.embed_model)

    t0 = time.monotonic()
    chunks: list[Chunk] = []
    for d in docs:
        chunks += chunk_document(d, tokenizer, cfg.chunk_tokens, cfg.chunk_overlap)
    t_chunk = time.monotonic() - t0
    by_source = Counter(c.source for c in chunks)
    print(f"chunked {len(docs):,} docs -> {len(chunks):,} chunks in {t_chunk:.0f}s  {dict(by_source)}")

    # Safety check: re-tokenise each chunk as the embedder will (with special tokens)
    # and count chunks over the model limit. Over-limit chunks get silently cut.
    lengths = [len(ids) for ids in tokenizer([c.text for c in chunks], add_special_tokens=True)["input_ids"]]
    over = sum(n > 512 for n in lengths)
    print(f"chunks over the 512-token model limit: {over}")

    embedder = Embedder(cfg.embed_model, cache=EmbeddingCache())
    t0 = time.monotonic()
    vecs = embedder.embed_passages([c.text for c in chunks], show_progress=True)
    t_embed = time.monotonic() - t0

    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "chunks.jsonl", "w") as f:
        for c in chunks:
            f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
    np.save(out_dir / "embeddings.npy", vecs)
    manifest = {
        "index": out_dir.name,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": cfg.to_dict(),
        "corpus_fingerprint": corpus_fingerprint(DOCS_PATH),
        "smoke_sample": smoke,
        "n_docs": len(docs),
        "n_chunks": len(chunks),
        "chunks_by_source": dict(by_source),
        "chunk_tokens_mean": round(float(np.mean([c.n_tokens for c in chunks])), 1),
        "chunks_over_model_limit": over,
        "embedding_dim": int(vecs.shape[1]),
        "seconds": {"chunking": round(t_chunk, 1), "embedding": round(t_embed, 1),
                    "total": round(time.monotonic() - t_start, 1)},
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"index written to {out_dir}  ({manifest['seconds']})")
    return manifest


def load(out_dir: Path) -> tuple[DenseIndex, dict]:
    manifest = json.loads((out_dir / "manifest.json").read_text())
    chunks = [Chunk(**json.loads(line)) for line in open(out_dir / "chunks.jsonl")]
    vecs = np.load(out_dir / "embeddings.npy")
    current = corpus_fingerprint(DOCS_PATH)
    if manifest["corpus_fingerprint"] != current:
        print(f"WARNING: index built on corpus {manifest['corpus_fingerprint']}, "
              f"current corpus is {current}. Rebuild the index.")
    return DenseIndex(vecs, chunks), manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", type=int, help="index eval gold docs + N random docs only")
    args = ap.parse_args()
    cfg = Phase1Config()
    out_dir = INDEX_ROOT / (cfg.name + ("_smoke" if args.smoke else ""))
    build(cfg, out_dir, smoke=args.smoke)


if __name__ == "__main__":
    main()
