"""Paths shared by every phase. Phase-specific settings live in each phase's config.py."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data"
DOCS_PATH = DATA / "processed" / "documents.jsonl"
INDEX_ROOT = DATA / "indexes"  # one sub-directory per phase / index name
CACHE_DIR = DATA / "cache"
EMBED_CACHE = CACHE_DIR / "embeddings.sqlite"
EVAL_DIR = ROOT / "eval"
DEFAULT_QUESTIONS = EVAL_DIR / "questions_v1.jsonl"
RESULTS_ROOT = ROOT / "results"  # results/<phase>/<run_name>/
ENV_FILE = ROOT / ".env"
