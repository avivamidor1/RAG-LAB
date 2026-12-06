"""Phase 8 layout rules: production code stands alone, and it is the system the phases measured."""

import ast
import importlib
from dataclasses import fields
from pathlib import Path

import pytest

from rag_lab.core.config import RAGConfig
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config

SRC = Path(__file__).resolve().parents[1] / "src" / "rag_lab"
PRODUCTION = ("core", "ingestion", "retrieval", "agent", "api", "eval")
PHASE8_FIELDS = {"contextualize_model", "contextualize_prompt", "history_turns", "checkpointer",
                 "route", "route_threshold", "route_model", "route_provider", "route_cache", "route_prompt", "route_policy", "dedupe", "route_selectable"}


def imported_modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(), filename=str(path))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.append(node.module)
    return out


def test_production_never_imports_experiments():
    """eval may *name* phases (eval/registry.py loads them by string); no production file imports them."""
    bad = []
    for pkg in PRODUCTION:
        for f in sorted((SRC / pkg).rglob("*.py")) if (SRC / pkg).exists() else []:
            bad += [f"{f.relative_to(SRC)}: {m}" for m in imported_modules(f) if m.startswith("rag_lab.experiments")]
    assert not bad, "production code imports experiments:\n" + "\n".join(bad)


def test_rag_config_is_phase6_default():
    """The served defaults are C1 exactly: every RAGConfig field Phase 6 has equals Phase6Config()'s,
    and the only fields Phase 6 lacks are Phase 8's conversation settings."""
    rag, p6 = RAGConfig(), Phase6Config()
    shared = [f.name for f in fields(rag) if hasattr(p6, f.name)]
    assert {f.name for f in fields(rag)} - set(shared) == PHASE8_FIELDS
    diff = {k: (getattr(rag, k), getattr(p6, k)) for k in shared if getattr(rag, k) != getattr(p6, k)}
    assert not diff
    assert (rag.variant, rag.index_dir, rag.collection_name) == (p6.variant, p6.index_dir, p6.collection_name)


@pytest.mark.parametrize("old,new", [
    ("phase3_chunking.bm25", "retrieval.bm25"),
    ("phase3_chunking.fusion", "retrieval.fusion"),
    ("phase3_chunking.retrieval", "retrieval.dense"),
    ("phase3_chunking.windows", "ingestion.chunking.windows"),
    ("phase3_chunking.structure", "ingestion.chunking.structure"),
    ("phase3_chunking.generation", "agent.sources"),
    ("phase4_rerank.rerank", "retrieval.rerank"),
    ("phase5_routing.backend", "retrieval.backends"),
    ("phase6_qdrant.backend", "retrieval.qdrant"),
])
def test_moved_modules_are_the_same_object(old, new):
    """An old path is an alias, not a copy: a monkeypatch through either name hits both."""
    assert importlib.import_module(f"rag_lab.experiments.phases.{old}") is importlib.import_module(f"rag_lab.{new}")


def test_cli_shims_keep_phase_configs():
    from rag_lab.experiments.phases.phase3_chunking import index as p3_index
    from rag_lab.experiments.phases.phase6_qdrant import indexer as p6_indexer
    from rag_lab.ingestion import index, qdrant_indexer

    assert p3_index.load is index.load and p6_indexer.build is qdrant_indexer.build
    assert type(p3_index.config_from_args([])).__name__ == "Phase3Config"
    assert type(index.config_from_args([])) is RAGConfig
