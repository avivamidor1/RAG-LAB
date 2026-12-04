"""Checkpointers: where a thread's conversation lives between requests.

  memory  in-process, lost on exit (the default: tests, evals, scripts)
  sqlite  data/checkpoints.sqlite, survives restarts (the API)

A thread is identified by `thread_id` in the invoke config; the same id continues the conversation,
a new id starts a fresh one. Keyed by thread only: there are no user accounts here.
"""

import sqlite3
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from rag_lab.core.paths import DATA

DEFAULT_DB = DATA / "checkpoints.sqlite"


def make_checkpointer(kind: str = "memory", path: Path | str = DEFAULT_DB):
    if kind == "memory":
        return InMemorySaver()
    if kind == "sqlite":
        from langgraph.checkpoint.sqlite import SqliteSaver

        Path(path).parent.mkdir(parents=True, exist_ok=True)
        # one connection shared by the API's worker threads; SqliteSaver serialises access itself
        return SqliteSaver(sqlite3.connect(str(path), check_same_thread=False))
    raise ValueError(f"checkpointer {kind!r}; options: sqlite, memory")


def thread_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}
