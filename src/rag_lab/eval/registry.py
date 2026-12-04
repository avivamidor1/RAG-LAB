"""Pipelines the eval harness can run, by name (`run_eval --phase <name>`).

The phase names are the historical ones (results/<name>/ and every config.json use them); the code
lives in rag_lab.experiments.phases since Phase 8.
"""

from importlib import import_module

from rag_lab.core.config import apply_overrides


PHASES = {
    "phase1_baseline": "rag_lab.experiments.phases.phase1_baseline.pipeline:Phase1Pipeline",
    "phase2_hybrid": "rag_lab.experiments.phases.phase2_hybrid.pipeline:Phase2Pipeline",
    "phase3_chunking": "rag_lab.experiments.phases.phase3_chunking.pipeline:Phase3Pipeline",
    "phase4_rerank": "rag_lab.experiments.phases.phase4_rerank.pipeline:Phase4Pipeline",
    "phase5_routing": "rag_lab.experiments.phases.phase5_routing.pipeline:Phase5Pipeline",
    "phase6_qdrant": "rag_lab.experiments.phases.phase6_qdrant.pipeline:Phase6Pipeline",
    "production": "rag_lab.agent.graph:RAGAgent",  # Phase 8+: the served agent (one stateless turn)
}


def load_pipeline(name: str, overrides: dict[str, str] | None = None, **kwargs):
    if name not in PHASES:
        raise SystemExit(f"unknown phase {name!r}; known: {', '.join(PHASES)}")
    module, cls_name = PHASES[name].split(":")
    cls = getattr(import_module(module), cls_name)
    if overrides:
        if not hasattr(cls, "config_cls"):
            raise SystemExit(f"{name} does not support --set overrides")
        kwargs["cfg"] = apply_overrides(cls.config_cls(), overrides)
    return cls(**kwargs)
