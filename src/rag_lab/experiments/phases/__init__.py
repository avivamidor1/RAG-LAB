"""One sub-package per phase, frozen as measured. Each phase is a complete, runnable pipeline.

A new phase started as a copy of the previous one, so
    diff -ru src/rag_lab/experiments/phases/phase1_baseline src/rag_lab/experiments/phases/phase2_hybrid
shows exactly what the strategy changed. Since Phase 8 the adopted code lives in the production
modules (core, ingestion, retrieval, agent, api); a phase file that moved there is a re-export here.
"""

from rag_lab.core.config import apply_overrides  # noqa: F401  (moved in Phase 8)
from rag_lab.eval.registry import PHASES, load_pipeline  # noqa: F401  (moved in Phase 8)
