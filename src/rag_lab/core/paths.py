"""Paths shared by every phase. Phase-specific settings live in each phase's config.py."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data"
DOCS_PATH = DATA / "processed" / "documents.jsonl"
INDEX_ROOT = DATA / "indexes"  # one sub-directory per phase / index name
CACHE_DIR = DATA / "cache"
EMBED_CACHE = CACHE_DIR / "embeddings.sqlite"
EVAL_DIR = ROOT / "eval"
# Dev set: v1 (q01-q30) + 62 blind questions (n01-n62), from 2026-12-03. The held-out test
# set (eval/holdout/questions_test.jsonl) is never a default: pass it explicitly, once per phase.
DEFAULT_QUESTIONS = EVAL_DIR / "questions_v2.jsonl"
RESULTS_ROOT = ROOT / "results"  # results/<phase>/<run_name>/
ENV_FILE = ROOT / ".env"
