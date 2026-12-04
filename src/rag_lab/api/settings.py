"""Service settings, read from the environment (and .env) once at startup.

  RAG_LAB_MAX_CONCURRENCY   pipeline runs at once (CPU-bound; set from experiment A2)   default 1
  RAG_LAB_QUEUE_TIMEOUT_S   longest wait for a free slot before 503 + Retry-After       default 10
  RAG_LAB_REQUEST_TIMEOUT_S longest pipeline run before 504                             default 30
  RAG_LAB_API_KEY           if set, every request except /health needs X-API-Key        unset
  RAG_LAB_SET               RAGConfig overrides, "key=value,key=value"                  unset
  RAG_LAB_WARMUP            run one search at startup so the first request isn't cold   1
  RAG_LAB_MEMORY            conversation memory: sqlite (data/checkpoints.sqlite) or memory   sqlite
"""

import os
from dataclasses import dataclass, field

from rag_lab.core.paths import ROOT


@dataclass(frozen=True)
class Settings:
    max_concurrency: int = 1  # A2: one run already uses every core (torch); more only time-slices
    queue_timeout_s: float = 10.0
    request_timeout_s: float = 30.0
    api_key: str | None = field(default=None, repr=False)  # never printed
    overrides: dict = field(default_factory=dict)
    warmup: bool = True
    memory: str = "sqlite"  # conversations survive a restart (D3); "memory" for tests

    @classmethod
    def from_env(cls) -> "Settings":
        env = ROOT / ".env"
        if env.exists():
            from dotenv import load_dotenv

            load_dotenv(env, override=False)
        sets = os.environ.get("RAG_LAB_SET", "")
        return cls(
            max_concurrency=int(os.environ.get("RAG_LAB_MAX_CONCURRENCY", 1)),
            queue_timeout_s=float(os.environ.get("RAG_LAB_QUEUE_TIMEOUT_S", 10)),
            request_timeout_s=float(os.environ.get("RAG_LAB_REQUEST_TIMEOUT_S", 30)),
            api_key=os.environ.get("RAG_LAB_API_KEY") or None,
            overrides=dict(kv.split("=", 1) for kv in sets.split(",") if kv.strip()),
            warmup=os.environ.get("RAG_LAB_WARMUP", "1").lower() not in ("0", "false", "no"),
            memory=os.environ.get("RAG_LAB_MEMORY", "sqlite"),
        )

    def __post_init__(self):
        if self.max_concurrency < 1 or self.queue_timeout_s <= 0 or self.request_timeout_s <= 0:
            raise ValueError("max_concurrency >= 1 and positive timeouts")
        if self.memory not in ("sqlite", "memory"):
            raise ValueError(f"memory={self.memory!r}; options: sqlite, memory")
