"""Configuration helpers shared by production code and experiments.

`RAGConfig` (the served system's settings, one flat dataclass) is added below in Phase 8;
`apply_overrides` turns `--set key=value` strings into a typed copy of any frozen config.
"""

from dataclasses import fields, replace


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
