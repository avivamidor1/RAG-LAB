"""Every Phase 5 knob. The first-stage index and retrieval are Phase 3's, the reranker is Phase
4's winner (R1: MiniLM over the top 50), and the pipeline becomes a LangGraph state machine:

  route -> [rewrite, rulebook only] -> retrieve (+ filter, + LARC structured fetch) -> rerank
        -> [grade evidence -> one corrective retry] -> generate | fallback

With router=none and grader=none (the defaults) it is exactly R1 (a test checks this).

  uv run python -m rag_lab.eval.run_eval --phase phase5_routing --set router=llm --set filter_mode=hard
"""

from dataclasses import dataclass

from rag_lab.core.paths import EVAL_DIR
from rag_lab.experiments.phases.phase4_rerank.config import Phase4Config

SOURCES = ("rulebook", "larc", "wikipedia", "reddit")
ROUTERS = ("none", "rules", "llm", "oracle")
FILTER_MODES = ("none", "hard", "union")
REWRITES = ("none", "rulebook")
GRADERS = ("none", "llm")
FALLBACKS = ("generate", "abstain")


@dataclass(frozen=True)
class Phase5Config(Phase4Config):
    name: str = "phase5_routing"
    reranker: str = "minilm"  # Phase 4's adopted R1

    # --- routing ------------------------------------------------------------------------
    # rules: regexes + vocabularies read from the index (editions, LARC suppliers). Free.
    # llm: the rules, plus gpt-4.1-mini for the source label (JSON schema). Cached per question.
    # oracle: the gold source and editions from the dev questions file: a ceiling, never a system.
    router: str = "none"
    router_model: str = "gpt-4.1-mini"
    oracle_questions: str = str(EVAL_DIR / "questions_v2.jsonl")

    # --- metadata filtering -------------------------------------------------------------
    # hard: first-stage search only inside the routed source (and edition, for rulebook/LARC).
    # union: the unfiltered top `rerank_depth` plus the filtered top `rerank_depth`, all reranked;
    #        a misroute can add candidates but never remove one.
    filter_mode: str = "none"

    # --- conditional rewrite: Phase 4's multi-query, applied only when route == rulebook ----
    rewrite: str = "none"

    # --- structured fetch: all LARC rows of the routed supplier + edition join the rerank pool
    structured_fetch: bool = False
    fetch_max_rows: int = 40  # larger suppliers (DHS, Donic, Butterfly: ~60 rows/edition) are skipped

    # --- evidence grader + one corrective retry (answer path only) -------------------------
    grader: str = "none"
    grader_model: str = "gpt-4.1-mini"
    max_retries: int = 1
    fallback: str = "generate"  # after a failed retry: generate anyway (flagged) or a fixed abstention

    # --- observability ------------------------------------------------------------------
    trace: bool = False  # Langfuse spans per node (localhost:3000, project rag-lab; see tracing.py)

    def __post_init__(self):
        super().__post_init__()
        for field, value, options in (("router", self.router, ROUTERS), ("filter_mode", self.filter_mode, FILTER_MODES),
                                      ("rewrite", self.rewrite, REWRITES), ("grader", self.grader, GRADERS),
                                      ("fallback", self.fallback, FALLBACKS)):
            if value not in options:
                raise ValueError(f"{field}={value!r}; options: {', '.join(options)}")
        if self.query != "none":
            raise ValueError("Phase 5 rewrites per route (rewrite=rulebook); keep Phase 4's query=none")
        if self.router == "none" and (self.filter_mode != "none" or self.rewrite != "none" or self.structured_fetch):
            raise ValueError("filter_mode, rewrite and structured_fetch need a router")
        if self.router == "oracle" and "holdout" in self.oracle_questions:
            raise ValueError("the oracle router never reads the held-out test set")
        if self.max_retries < 0 or self.fetch_max_rows < 1:
            raise ValueError("max_retries >= 0 and fetch_max_rows >= 1")
