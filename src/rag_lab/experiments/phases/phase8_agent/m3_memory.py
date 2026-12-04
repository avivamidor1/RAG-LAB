"""M3: conversation memory on the real index and Qdrant, with the offline FakeLLM (free).

  1. Two threads, turns interleaved A1 B1 A2 B2 A3 B3, in one process with a SqliteSaver file.
     Checked: first turns run no rewrite, every later turn does, and each thread's history holds
     only its own turns. Measured: checkpoint bytes per turn (the SQLite blobs the turn added) and
     the size of each thread's latest checkpoint.
  2. A second process (a restart) opens the same file and continues thread A: its rewrite must
     see A1-A3 and nothing of B.

  uv run python -m rag_lab.experiments.phases.phase8_agent.m3_memory
"""

import json
import sqlite3
import subprocess
import sys

from rag_lab.agent.graph import RAGAgent
from rag_lab.agent.memory import make_checkpointer
from rag_lab.core.config import RAGConfig
from rag_lab.core.paths import CACHE_DIR, EVAL_DIR, RESULTS_ROOT

DB = CACHE_DIR / "m3_checkpoints.sqlite"
OUT = RESULTS_ROOT / "production" / "M3-memory"


def dialogue(did: str) -> list[str]:
    return next(d["turns"] for d in map(json.loads, open(EVAL_DIR / "dialogues_v1.jsonl")) if d["id"] == did)


def blob_bytes(db, thread: str) -> int:
    if not db.exists():
        return 0
    con = sqlite3.connect(db)
    if not con.execute("SELECT name FROM sqlite_master WHERE name = 'checkpoints'").fetchone():
        con.close()
        return 0  # SqliteSaver creates its tables on the first write
    a = con.execute("SELECT COALESCE(SUM(LENGTH(checkpoint) + LENGTH(metadata)), 0) FROM checkpoints WHERE thread_id = ?",
                    (thread,)).fetchone()[0]
    b = con.execute("SELECT COALESCE(SUM(LENGTH(value)), 0) FROM writes WHERE thread_id = ?", (thread,)).fetchone()[0]
    con.close()
    return a + b


def latest_checkpoint_bytes(db, thread: str) -> int:
    con = sqlite3.connect(db)
    n = con.execute("SELECT LENGTH(checkpoint) FROM checkpoints WHERE thread_id = ? ORDER BY checkpoint_id DESC LIMIT 1",
                    (thread,)).fetchone()[0]
    con.close()
    return n


def agent() -> RAGAgent:
    return RAGAgent(RAGConfig(checkpointer="sqlite"), fake_llm=True, checkpointer=make_checkpointer("sqlite", DB))


def write_phase() -> dict:
    DB.unlink(missing_ok=True)
    a, b = dialogue("d06"), dialogue("d11")  # three turns each
    ag = agent()
    turns = []
    for i in range(3):
        for tid, q in (("thread-A", a[i]), ("thread-B", b[i])):
            before = blob_bytes(DB, tid)
            ans, _ = ag.ask(q, tid)
            nodes = [c.get("node") for c in ans.info["llm_calls"]]
            turns.append({"thread": tid, "turn": i + 1, "llm_nodes": nodes,
                          "bytes_added": blob_bytes(DB, tid) - before,
                          "latest_checkpoint_bytes": latest_checkpoint_bytes(DB, tid),
                          "history_questions": [t["question"] for t in ag.history(tid)]})
    ok_rewrites = all((t["llm_nodes"] == ["generate"]) == (t["turn"] == 1) for t in turns)
    own = {"thread-A": a, "thread-B": b}
    ok_isolation = all(t["history_questions"] == own[t["thread"]][: t["turn"]] for t in turns)
    return {"turns": turns, "rewrite_only_on_follow_ups": ok_rewrites, "threads_isolated": ok_isolation,
            "max_bytes_added_per_turn": max(t["bytes_added"] for t in turns),
            "max_latest_checkpoint_bytes": max(t["latest_checkpoint_bytes"] for t in turns)}


def resume_phase() -> dict:
    ag = agent()  # a fresh process: nothing in memory, only the file
    before_a, before_b = ag.history("thread-A"), ag.history("thread-B")
    ans, _ = ag.ask("Which of them is the slowest?", "thread-A")
    rewrite_msgs = [c for c in ans.info["llm_calls"] if c.get("node") == "contextualize"]
    after_a, after_b = ag.history("thread-A"), ag.history("thread-B")
    return {"history_before": {"A": len(before_a), "B": len(before_b)}, "rewrote": bool(rewrite_msgs),
            "history_after": {"A": len(after_a), "B": len(after_b)},
            "a_questions": [t["question"] for t in after_a]}


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--resume":
        print(json.dumps(resume_phase()))
        return
    written = write_phase()
    proc = subprocess.run([sys.executable, "-m", "rag_lab.experiments.phases.phase8_agent.m3_memory", "--resume"],
                          capture_output=True, text=True, check=True)
    resumed = json.loads(proc.stdout.strip().splitlines()[-1])
    resumed["ok"] = (resumed["history_before"] == {"A": 3, "B": 3} and resumed["rewrote"]
                     and resumed["history_after"] == {"A": 4, "B": 3})
    OUT.mkdir(parents=True, exist_ok=True)
    result = {"write": written, "restart": resumed}
    (OUT / "summary.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps({k: v for k, v in written.items() if k != "turns"} | {"restart_ok": resumed["ok"]}, indent=2))
    DB.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
