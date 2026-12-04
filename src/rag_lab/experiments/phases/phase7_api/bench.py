"""Phase 7 experiments A0-A3 against a real uvicorn server (started and stopped here), on dev v2.

  uv run python -m rag_lab.experiments.phases.phase7_api.bench a0 a1 a2 a3

  a0  parity: /search top 20 vs the in-process run results/phase6_qdrant/P6-default
  a1  latency: HTTP overhead per request, cold start, first request with and without warm-up
  a2  concurrency: 8 clients vs MAX_CONCURRENCY 1/2/4/8 (throughput, p50/p95), then overload
      with a short queue timeout (503s instead of unbounded latency)
  a3  failure drills: Qdrant stopped and restarted under a running API, no LLM key, request timeout

  a4  /ask smoke test on 5 dev questions with tracing on (the only paid one, ~$0.01)

a0-a3 are free: only /search and /health are called (a3's no-key drill calls /ask, which refuses
before any LLM call). Results: results/phase7_api/bench/<name>.json; server logs: data/cache/phase7_api_logs/.
"""

import argparse
import json
import os
import statistics as st
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from rag_lab.core.paths import CACHE_DIR, DEFAULT_QUESTIONS, RESULTS_ROOT, ROOT

OUT = RESULTS_ROOT / "phase7_api" / "bench"
LOGS = CACHE_DIR / "phase7_api_logs"
PORT = 8077
URL = f"http://127.0.0.1:{PORT}"
REFERENCE = RESULTS_ROOT / "phase6_qdrant" / "P6-default" / "retrieval.jsonl"


def questions() -> list[dict]:
    if "holdout" in str(DEFAULT_QUESTIONS):
        raise SystemExit("never the held-out test set")
    return [json.loads(line) for line in open(DEFAULT_QUESTIONS)]


def pct(xs, p) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1)))]


def stats_ms(xs) -> dict:
    return {"p50_ms": round(1000 * st.median(xs), 1), "p95_ms": round(1000 * pct(xs, 0.95), 1)} if xs else {}


class Server:
    """uvicorn in a subprocess with its own environment; measures time to first healthy /health."""

    def __init__(self, name: str, **env):
        self.name, self.env = name, {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
                                     "RAG_LAB_QUEUE_TIMEOUT_S": "120", **{k: str(v) for k, v in env.items()}}

    def __enter__(self):
        LOGS.mkdir(parents=True, exist_ok=True)
        self.log = open(LOGS / f"{self.name}.log", "w")
        t0 = time.perf_counter()
        self.proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "rag_lab.experiments.phases.phase7_api.app:app",
                                      "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"],
                                     cwd=ROOT, env=self.env, stdout=self.log, stderr=subprocess.STDOUT)
        while True:
            if self.proc.poll() is not None:
                raise RuntimeError(f"server {self.name} exited; see {LOGS / self.name}.log")
            try:
                if httpx.get(f"{URL}/health", timeout=2).status_code in (200, 503):
                    h = httpx.get(f"{URL}/health", timeout=5).json()
                    if h["models_loaded"]:
                        break
            except httpx.TransportError:
                pass
            if time.perf_counter() - t0 > 180:
                raise TimeoutError("server did not start in 180 s")
            time.sleep(0.2)
        self.ready_s = time.perf_counter() - t0
        self.health = h
        return self

    def __exit__(self, *exc):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()


def search(client: httpx.Client, q: str, k: int = 5) -> tuple[httpx.Response, float]:
    t0 = time.perf_counter()
    r = client.post(f"{URL}/search", json={"question": q, "top_k": k}, timeout=300)
    return r, time.perf_counter() - t0


# ---------------------------------------------------------------------- experiments
def a0() -> dict:
    ref = {r["id"]: r for r in map(json.loads, open(REFERENCE))}
    rows = []
    with Server("a0") as s, httpx.Client() as c:
        for q in questions():
            r, _ = search(c, q["question"], 20)
            got = r.json()["sources"]
            want = ref[q["id"]]["top"]
            ids_g, ids_w = [x["chunk_id"] for x in got], [x["chunk_id"] for x in want]
            sc_g, sc_w = [round(x["score"], 3) for x in got], [round(x["score"], 3) for x in want]
            rows.append({"id": q["id"], "top5_same": ids_g[:5] == ids_w[:5], "top20_same": ids_g == ids_w,
                         "top20_scores_same": sc_g == sc_w,
                         "first_diff": next((i + 1 for i, (a, b) in enumerate(zip(ids_g, ids_w)) if a != b), None)})
        backend = s.health["backend"]
    diffs = [r for r in rows if not r["top20_same"]]
    return {"backend": backend, "n": len(rows), "top5_identical": sum(r["top5_same"] for r in rows),
            "top20_identical": sum(r["top20_same"] for r in rows),
            "top20_diffs_with_identical_score_sequence": sum(r["top20_scores_same"] for r in diffs),
            "diffs": [{k: r[k] for k in ("id", "first_diff", "top20_scores_same")} for r in diffs]}


def a1() -> dict:
    qs = [q["question"] for q in questions()]
    out = {}
    for warm in (True, False):
        with Server(f"a1-warmup{int(warm)}", RAG_LAB_WARMUP=int(warm)) as s, httpx.Client() as c:
            first, first_s = search(c, qs[0])
            walls, overhead, pipeline = [], [], []
            for q in qs[1:]:
                r, wall = search(c, q)
                total = r.json()["latency"]["total_ms"] / 1000
                walls.append(wall), pipeline.append(total), overhead.append(wall - total)
            out[f"warmup_{warm}"] = {
                "process_start_to_healthy_s": round(s.ready_s, 2), "service_startup_s": s.health["startup_s"],
                "warmup_s": s.health["warmup_s"], "first_request_ms": round(1000 * first_s, 1),
                "first_request_pipeline_ms": first.json()["latency"]["total_ms"],
                "steady": {"client_wall": stats_ms(walls), "pipeline": stats_ms(pipeline),
                           "http_overhead": stats_ms(overhead)},
                "first_vs_steady_p50": round(first_s / st.median(walls), 2)}
    return out


def load(n_clients: int, qs: list[str]) -> dict:
    """n_clients threads share the question list; returns throughput and latency of successes."""
    lat, codes, queued, pipeline = [], {}, [], []

    def worker(chunk):
        with httpx.Client() as c:
            for q in chunk:
                r, wall = search(c, q)
                codes[r.status_code] = codes.get(r.status_code, 0) + 1
                if r.status_code == 200:
                    lat.append(wall)
                    queued.append(r.json()["latency"]["queued_ms"] / 1000)
                    pipeline.append(r.json()["latency"]["total_ms"] / 1000)

    chunks = [qs[i::n_clients] for i in range(n_clients)]
    t0 = time.perf_counter()
    with ThreadPoolExecutor(n_clients) as pool:
        list(pool.map(worker, chunks))
    elapsed = time.perf_counter() - t0
    return {"clients": n_clients, "requests": len(qs), "elapsed_s": round(elapsed, 1),
            "throughput_rps": round(codes.get(200, 0) / elapsed, 2), "status_codes": codes,
            "latency": stats_ms(lat), "queued": stats_ms(queued), "pipeline": stats_ms(pipeline)}


def a2() -> dict:
    qs = [q["question"] for q in questions()]
    out = {"caps": {}}
    for cap in (1, 2, 4, 8):
        with Server(f"a2-cap{cap}", RAG_LAB_MAX_CONCURRENCY=cap):
            search(httpx.Client(), qs[0])
            out["caps"][cap] = load(8, qs)
            if cap == 2:
                out["cap2_one_client"] = load(1, qs)
    peak = max(v["throughput_rps"] for v in out["caps"].values())
    out["chosen_cap"] = min(c for c, v in out["caps"].items() if v["throughput_rps"] >= 0.9 * peak)
    with Server("a2-overload", RAG_LAB_MAX_CONCURRENCY=out["chosen_cap"], RAG_LAB_QUEUE_TIMEOUT_S=2):
        out["overload_24_clients_queue_2s"] = load(24, qs * 2)
    return out


def a3() -> dict:
    out = {}
    q = questions()[0]["question"]
    compose = ["docker", "compose", "-f", str(ROOT / "docker-compose.yml")]
    with Server("a3-qdrant") as s, httpx.Client() as c:
        out["before"] = {"health": httpx.get(f"{URL}/health").status_code, "search": search(c, q)[0].status_code}
        subprocess.run(compose + ["stop", "qdrant"], check=True, capture_output=True)
        t0 = time.perf_counter()
        h = httpx.get(f"{URL}/health", timeout=10)
        r, wall = search(c, q)
        out["qdrant_stopped"] = {"health": h.status_code, "health_status": h.json()["status"],
                                 "health_ms": round(1000 * (time.perf_counter() - t0), 1),
                                 "search": r.status_code, "error": r.json().get("error"),
                                 "retry_after": r.headers.get("Retry-After"), "search_ms": round(1000 * wall, 1)}
        subprocess.run(compose + ["start", "qdrant"], check=True, capture_output=True)
        t0 = time.perf_counter()
        while search(c, q)[0].status_code != 200:
            if time.perf_counter() - t0 > 120:
                break
            time.sleep(0.25)
        out["qdrant_restarted"] = {"search_ok_after_s": round(time.perf_counter() - t0, 1),
                                   "health": httpx.get(f"{URL}/health").status_code, "api_restarted": False,
                                   "api_pid_unchanged": s.proc.poll() is None}
    with Server("a3-nokey", OPENAI_API_KEY="") as s, httpx.Client() as c:
        a = c.post(f"{URL}/ask", json={"question": q}, timeout=30)
        out["no_llm_key"] = {"ask": a.status_code, "error": a.json().get("error"), "search": search(c, q)[0].status_code,
                             "health_llm_configured": s.health["llm_configured"]}
    with Server("a3-timeout", RAG_LAB_REQUEST_TIMEOUT_S=0.05) as s, httpx.Client() as c:
        r, wall = search(c, q)
        time.sleep(1)
        out["request_timeout_50ms"] = {"search": r.status_code, "error": r.json().get("error"),
                                       "ms": round(1000 * wall, 1),
                                       "in_flight_after_1s": httpx.get(f"{URL}/health").json()["in_flight"]}
    return out


def a4() -> dict:
    """Paid smoke test (~$0.01): /ask on the first 5 dev questions, with Langfuse tracing on."""
    rows = []
    with Server("a4", RAG_LAB_SET="trace=true") as s, httpx.Client() as c:
        for q in questions()[:5]:
            t0 = time.perf_counter()
            r = c.post(f"{URL}/ask", json={"question": q["question"]}, timeout=120)
            b = r.json()
            labels = {x["label"] for x in b.get("sources", [])}
            rows.append({"id": q["id"], "status": r.status_code, "ms": round(1000 * (time.perf_counter() - t0)),
                         "citations": b.get("citations"), "citations_resolve": set(b.get("citations", [])) <= labels,
                         "cited_flags_match": {x["label"] for x in b.get("sources", []) if x["cited"]} == set(b.get("citations", [])),
                         "invalid_citations": b.get("invalid_citations"), "cost_usd": b.get("cost_usd"),
                         "model": b.get("model"), "trace_id": bool(b.get("trace_id")),
                         "generate_ms": b.get("latency", {}).get("generate_ms"), "answer_chars": len(b.get("answer", ""))})
        tracing = s.health["config"]
    return {"n": len(rows), "all_200": all(r["status"] == 200 for r in rows),
            "all_citations_resolve": all(r["citations_resolve"] and r["cited_flags_match"] for r in rows),
            "traced": sum(r["trace_id"] for r in rows), "cost_usd": round(sum(r["cost_usd"] or 0 for r in rows), 4),
            "p50_ms": st.median(r["ms"] for r in rows), "config": tracing, "rows": rows}


EXPERIMENTS = {"a0": a0, "a1": a1, "a2": a2, "a3": a3, "a4": a4}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("experiments", nargs="+", choices=list(EXPERIMENTS))
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for name in args.experiments:
        res = {"machine_note": "macOS, Qdrant in the Docker VM, CPU torch; this machine, not a production number",
               **EXPERIMENTS[name]()}
        (OUT / f"{name}.json").write_text(json.dumps(res, indent=1))
        print(f"== {name}\n{json.dumps(res, indent=1)}", flush=True)


if __name__ == "__main__":
    main()
