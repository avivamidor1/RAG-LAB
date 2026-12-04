"""Moved to rag_lab.ingestion.index in Phase 8. This module re-exports it and keeps the Phase 3
command line, so `--set` experiments still read Phase3Config:

  uv run python -m rag_lab.experiments.phases.phase3_chunking.index --set larc=suppliers
"""

import argparse

from rag_lab.core.config import apply_overrides
from rag_lab.experiments.phases.phase3_chunking.config import Phase3Config
from rag_lab.ingestion.index import build, load, load_tokenizer, report  # noqa: F401


def config_from_args(sets: list[str]) -> Phase3Config:
    pairs = dict(s.split("=", 1) for s in sets)
    return apply_overrides(Phase3Config(), pairs) if pairs else Phase3Config()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="config override (repeatable)")
    ap.add_argument("--report", metavar="DOC_ID", help="print the chunks of one document and exit")
    ap.add_argument("--out", help="with --report: also write the report to this file")
    args = ap.parse_args()
    cfg = config_from_args(args.set)
    if args.report:
        text = report(cfg, args.report)
        if args.out:
            with open(args.out, "w") as f:
                f.write(text)
        print(text)
    else:
        build(cfg)


if __name__ == "__main__":
    main()
