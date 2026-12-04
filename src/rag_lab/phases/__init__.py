"""One sub-package per phase. Each phase is a complete, runnable pipeline.

A new phase starts as a copy of the previous one, so
    diff -ru src/rag_lab/phases/phase1_baseline src/rag_lab/phases/phase2_hybrid
shows exactly what the strategy changed. Shared code (corpus, embeddings cache,
LLM client, eval harness and metrics) lives outside `phases/` and is the same for all.
"""

from dataclasses import fields, replace
from importlib import import_module

PHASES = {
    "phase1_baseline": "rag_lab.phases.phase1_baseline.pipeline:Phase1Pipeline",
    "phase2_hybrid": "rag_lab.phases.phase2_hybrid.pipeline:Phase2Pipeline",
    "phase3_chunking": "rag_lab.phases.phase3_chunking.pipeline:Phase3Pipeline",
    "phase4_rerank": "rag_lab.phases.phase4_rerank.pipeline:Phase4Pipeline",
    "phase5_routing": "rag_lab.phases.phase5_routing.pipeline:Phase5Pipeline",
    "phase6_qdrant": "rag_lab.phases.phase6_qdrant.pipeline:Phase6Pipeline",
}


def apply_overrides(cfg, overrides: dict[str, str]):
    """Return a copy of a frozen config dataclass with string overrides ("rrf_k": "30")
    converted to each field's type. Unknown keys are an error, not silently ignored."""
    known = {f.name: f for f in fields(cfg)}
    changes = {}
    for key, raw in overrides.items():
        if key not in known:
            raise SystemExit(f"unknown config field {key!r}; known: {', '.join(known)}")
        current = getattr(cfg, key)
        if isinstance(current, bool):
            if raw.lower() not in ("true", "false", "1", "0"):
                raise SystemExit(f"{key} expects true/false, got {raw!r}")
            changes[key] = raw.lower() in ("true", "1")
        else:
            changes[key] = type(current)(raw)
    return replace(cfg, **changes)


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
