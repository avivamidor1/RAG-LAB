"""First-stage measurements for Phase 6 (Q0-Q5) on the dev questions: what the end-to-end eval
can't show (dense/sparse candidate lists, recall vs exact, per-call latency, memory, updates).

  uv run python -m rag_lab.experiments.phases.phase6_qdrant.bench parity      # Q0: NumPy vs Qdrant exact, per retriever
  uv run python -m rag_lab.experiments.phases.phase6_qdrant.bench hnsw        # Q1: HNSW recall@50 vs exact, by hnsw_ef
  uv run python -m rag_lab.experiments.phases.phase6_qdrant.bench fusion      # Q2: server- vs client-side RRF
  uv run python -m rag_lab.experiments.phases.phase6_qdrant.bench quant       # Q3: int8 recall and memory
  uv run python -m rag_lab.experiments.phases.phase6_qdrant.bench filters     # Q4: filtered search vs NumPy masks
  uv run python -m rag_lab.experiments.phases.phase6_qdrant.bench updates     # Q5: idf_modifier parity, upsert/delete

Results go to results/phase6_qdrant/bench/<name>.json. Never reads the held-out test set.
"""

import argparse
import json
import statistics as st
import subprocess
import time
from dataclasses import replace

import numpy as np
from qdrant_client import QdrantClient, models

from rag_lab.core.paths import DEFAULT_QUESTIONS, RESULTS_ROOT
from rag_lab.core.embeddings import Embedder
from rag_lab.experiments.phases.phase3_chunking import index as index_mod
from rag_lab.experiments.phases.phase5_routing.backend import NumpyBackend, SearchFilter, hybrid
from rag_lab.experiments.phases.phase5_routing.graph import route_filter
from rag_lab.experiments.phases.phase5_routing.router import Router, Vocab
from rag_lab.experiments.phases.phase6_qdrant import indexer
from rag_lab.experiments.phases.phase6_qdrant.backend import QdrantBackend
from rag_lab.experiments.phases.phase6_qdrant.config import Phase6Config

OUT = RESULTS_ROOT / "phase6_qdrant" / "bench"
K = 50  # R1's candidate depth per retriever


class Bench:
    def __init__(self, questions=DEFAULT_QUESTIONS):
        if "holdout" in str(questions):
            raise SystemExit("the bench never reads the held-out test set")
        self.cfg = Phase6Config(fusion="client", bm25="baked")  # Q0's parity configuration is the reference
        self.index = index_mod.load(self.cfg)
        dense, bm25, _ = self.index
        self.numpy = NumpyBackend(dense, bm25)
        self.client = QdrantClient(url=self.cfg.qdrant_url, timeout=60)
        self.questions = [json.loads(line) for line in open(questions)]
        emb = Embedder(self.cfg.embed_model)
        self.qvecs = [emb.embed_query(q["question"], prefix=self.cfg.query_prefix) for q in self.questions]

    def qdrant(self, **overrides) -> QdrantBackend:
        cfg = replace(self.cfg, **overrides)
        return QdrantBackend(QdrantClient(url=cfg.qdrant_url, prefer_grpc=cfg.prefer_grpc, timeout=60), cfg,
                             self.numpy.chunks, self.numpy._bm25)

    def timed(self, fn, *args):
        t0 = time.perf_counter()
        out = fn(*args)
        return out, time.perf_counter() - t0


def ms(xs) -> dict:
    xs = sorted(xs)
    return {"p50_ms": round(1000 * st.median(xs), 2), "p95_ms": round(1000 * xs[int(0.95 * (len(xs) - 1))], 2)}


def compare(a: list[tuple[int, float]], b: list[tuple[int, float]]) -> dict:
    """How two top-k lists differ: same order, same set, and the score gap at each disagreement."""
    ia, ib = [i for i, _ in a], [i for i, _ in b]
    first = next((r for r, (x, y) in enumerate(zip(ia, ib)) if x != y), None)
    sa, sb = dict(a), dict(b)
    common = set(sa) & set(sb)
    return {"same_order": ia == ib, "same_set": set(ia) == set(ib), "recall": len(set(ia) & set(ib)) / max(len(ia), 1),
            "first_diff_rank": None if first is None else first + 1,
            "gap_at_first_diff": None if first is None else abs(a[first][1] - b[first][1]),
            "max_score_diff": max((abs(sa[i] - sb[i]) for i in common), default=0.0),
            "only_a": sorted(set(ia) - set(ib)), "only_b": sorted(set(ib) - set(ia))}


def tie_recall(ref: list[tuple[int, float]], got: list[tuple[int, float]], tol: float = 1e-6) -> float:
    """Recall that treats equal scores as equal: a returned item counts if its (exact) score reaches the
    exact list's last score. Identical chunks (one rulebook section in ten editions, repeated LARC rows)
    have identical vectors, so an approximate search may return another copy: plain recall calls that a
    miss, this doesn't. Valid when `got` carries exact scores (HNSW and rescored int8 both do)."""
    if not ref:
        return 1.0
    kth = ref[-1][1]
    return min(1.0, sum(s >= kth - tol for _, s in got) / len(ref))


def tie_explained(ref: list[tuple[int, float]], got: list[tuple[int, float]], tol: float) -> bool:
    """True if every disagreement is between items whose scores differ by at most `tol` (a near-tie)."""
    s = dict(ref) | {i: v for i, v in got if i not in dict(ref)}
    for (x, _), (y, _) in zip(ref, got):
        if x != y and abs(s[x] - s[y]) > tol:
            return False
    return True


# ---------------------------------------------------------------------- experiments
def parity(b: Bench) -> dict:
    """Q0: NumPy vs Qdrant exact, dense and sparse top-50 separately, plus fused top-50 and latency."""
    q = b.qdrant()
    rows, lat = [], {"numpy_dense": [], "numpy_sparse": [], "qdrant_dense": [], "qdrant_sparse": []}
    for question, vec in zip(b.questions, b.qvecs):
        text = question["question"]
        nd, t1 = b.timed(b.numpy.dense, vec, K)
        ns, t2 = b.timed(b.numpy.sparse, text, K)
        qd, t3 = b.timed(q.dense, vec, K)
        qs, t4 = b.timed(q.sparse, text, K)
        for key, t in zip(lat, (t1, t2, t3, t4)):
            lat[key].append(t)
        fused_n = hybrid(b.numpy, vec, text, K)
        fused_q = hybrid(q, vec, text, K)
        rows.append({"id": question["id"], "dense": compare(nd, qd), "sparse": compare(ns, qs),
                     "fused": compare(fused_n, fused_q),
                     "dense_tie": tie_explained(nd, qd, 1e-6), "sparse_tie": tie_explained(ns, qs, 1e-4)})
    summary = {}
    for kind in ("dense", "sparse", "fused"):
        summary[kind] = {"same_order": sum(r[kind]["same_order"] for r in rows),
                         "same_set": sum(r[kind]["same_set"] for r in rows),
                         "max_score_diff": max(r[kind]["max_score_diff"] for r in rows)}
    summary["dense"]["diffs_all_near_ties"] = sum(r["dense_tie"] for r in rows if not r["dense"]["same_order"])
    summary["sparse"]["diffs_all_near_ties"] = sum(r["sparse_tie"] for r in rows if not r["sparse"]["same_order"])
    summary["latency"] = {k: ms(v) for k, v in lat.items()}
    return {"n": len(rows), "summary": summary, "rows": rows}


def hnsw(b: Bench, efs=(16, 32, 64, 128, 256)) -> dict:
    """Q1: dense top-50 recall of HNSW vs exact Qdrant, and latency, per hnsw_ef."""
    exact = b.qdrant()
    ref = [exact.dense(v, K) for v in b.qvecs]
    lat_exact = [b.timed(exact.dense, v, K)[1] for v in b.qvecs]
    out = {"exact": ms(lat_exact)}
    for ef in efs:
        h = b.qdrant(search="hnsw", hnsw_ef=ef)
        got, lat = zip(*(b.timed(h.dense, v, K) for v in b.qvecs))
        rec = [compare(r, g)["recall"] for r, g in zip(ref, got)]
        trec = [tie_recall(r, g) for r, g in zip(ref, got)]
        out[f"ef{ef}"] = {"mean_recall@50": round(float(np.mean(rec)), 4), "min_recall@50": min(rec),
                          "questions_below_1": sum(r < 1 for r in rec),
                          "mean_tie_recall@50": round(float(np.mean(trec)), 4), "min_tie_recall@50": min(trec),
                          "questions_tie_below_1": sum(r < 1 for r in trec),
                          "worst": sorted(zip(trec, (q["id"] for q in b.questions)))[:5],
                          "top10_changed": sum([i for i, _ in r[:10]] != [i for i, _ in g[:10]] for r, g in zip(ref, got)),
                          **ms(lat)}
    return out


def fusion(b: Bench) -> dict:
    """Q2: server-side RRF (one request) vs client-side (two requests + rrf()) over HTTP and gRPC."""
    out = {}
    for proto in ("http", "grpc"):
        q = b.qdrant(prefer_grpc=proto == "grpc")
        cl, sv, lc, ls = [], [], [], []
        for question, vec in zip(b.questions, b.qvecs):
            c, t1 = b.timed(hybrid, q, vec, question["question"], K)
            s, t2 = b.timed(q.hybrid, vec, question["question"], K)
            cl.append(c), sv.append(s), lc.append(t1), ls.append(t2)
        out[proto] = {
            "client": ms(lc), "server": ms(ls),
            "top20_same_order": sum([i for i, _ in c[:20]] == [i for i, _ in s[:20]] for c, s in zip(cl, sv)),
            "top50_same_set": sum({i for i, _ in c} == {i for i, _ in s} for c, s in zip(cl, sv)),
            "top50_diffs_all_ties": sum(tie_explained(c, s, 1e-9) for c, s in zip(cl, sv)
                                        if [i for i, _ in c] != [i for i, _ in s]),
            "max_score_diff": max(compare(c, s)["max_score_diff"] for c, s in zip(cl, sv))}
    return out


def container_mem_mib() -> float | None:
    try:
        out = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", "rag-lab-qdrant-1"],
                             capture_output=True, text=True, timeout=30).stdout.split("/")[0].strip()
        val, unit = float(out[:-3]), out[-3:]
        return round(val * {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024}[unit], 1)
    except Exception:
        return None


def collection_disk_mib(name: str) -> dict:
    """Disk use of a collection by component, summed over its segments (du inside the container).
    `dense_int8` is the quantized copy; the float32 originals stay in `vector_storage-dense` for rescoring."""
    cmd = ["docker", "exec", "rag-lab-qdrant-1", "bash", "-c",
           f"cd /qdrant/storage/collections/{name} && du -sk . && du -sk 0/segments/*/* && "
           "(du -sk 0/segments/*/vector_storage-dense/quantized.data 2>/dev/null || true)"]
    lines = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout.strip().split("\n")
    out: dict[str, float] = {}
    for line in lines:
        kb, path = line.split("\t")
        key = "total" if path == "." else "dense_int8" if path.endswith("quantized.data") else path.rsplit("/", 1)[-1]
        out[key] = out.get(key, 0) + int(kb) / 1024
    return {k: round(v, 1) for k, v in sorted(out.items(), key=lambda kv: -kv[1]) if v >= 0.5}


def quant(b: Bench) -> dict:
    """Q3: int8 scalar quantization (rescored with the originals) vs exact and vs HNSW without it."""
    cfg = replace(b.cfg, quantization="int8")
    indexer.build(cfg, client=b.client, index=b.index)
    exact = b.qdrant()
    ref = [exact.dense(v, K) for v in b.qvecs]
    out = {"disk_mib": {"float32": collection_disk_mib(b.cfg.collection_name),
                        "int8": collection_disk_mib(cfg.collection_name)}}
    for label, over in (("hnsw128_float", dict(search="hnsw", hnsw_ef=128)),
                        ("hnsw128_int8", dict(search="hnsw", hnsw_ef=128, quantization="int8")),
                        ("hnsw128_int8_os2", dict(search="hnsw", hnsw_ef=128, quantization="int8", quant_oversampling=2.0)),
                        ("exact_int8", dict(quantization="int8"))):
        q = b.qdrant(**over)
        got, lat = zip(*(b.timed(q.dense, v, K) for v in b.qvecs))
        rec = [compare(r, g)["recall"] for r, g in zip(ref, got)]
        trec = [tie_recall(r, g) for r, g in zip(ref, got)]
        out[label] = {"mean_recall@50": round(float(np.mean(rec)), 4), "min_recall@50": min(rec),
                      "mean_tie_recall@50": round(float(np.mean(trec)), 4), "min_tie_recall@50": min(trec),
                      "top10_changed": sum([i for i, _ in r[:10]] != [i for i, _ in g[:10]] for r, g in zip(ref, got)),
                      **ms(lat)}
    return out


def oracle_filters(b: Bench) -> list[tuple[str, SearchFilter]]:
    router = Router("oracle", Vocab.from_chunks(b.numpy.chunks), lambda: None, "", None, str(DEFAULT_QUESTIONS))
    out = []
    for q in b.questions:
        flt = route_filter(router.route(q["question"]).__dict__) if q.get("sources") else SearchFilter()
        if flt:
            out.append((q["id"], flt))
    return out


def filters(b: Bench) -> dict:
    """Q4: S2's oracle filters (source + edition) and single-edition LARC filters, Qdrant vs NumPy masks."""
    qx, qh = b.qdrant(), b.qdrant(search="hnsw", hnsw_ef=128)
    by_id = dict(zip((q["id"] for q in b.questions), zip(b.questions, b.qvecs)))
    cases = oracle_filters(b)
    larc_editions = sorted({c.metadata.get("edition") for c in b.numpy.chunks if c.source == "larc"} - {None, ""})
    small = [SearchFilter(sources=("larc",), editions=(e,)) for e in larc_editions[-3:]]
    out = {"n_oracle_filtered": len(cases)}
    for label, q in (("exact", qx), ("hnsw128", qh)):
        res = {"dense_same_order": 0, "dense_same_set": 0, "sparse_same_order": 0, "recall": [], "lat_n": [], "lat_q": []}
        for qid, flt in cases:
            question, vec = by_id[qid]
            (nd, tn), (qd, tq) = b.timed(b.numpy.dense, vec, K, flt), b.timed(q.dense, vec, K, flt)
            c = compare(nd, qd)
            res["dense_same_order"] += c["same_order"]
            res["dense_same_set"] += c["same_set"]
            res["recall"].append(c["recall"])
            res.setdefault("tie", []).append(tie_recall(nd, qd))
            res["sparse_same_order"] += compare(b.numpy.sparse(question["question"], K, flt),
                                                q.sparse(question["question"], K, flt))["same_order"]
            res["lat_n"].append(tn), res["lat_q"].append(tq)
        small_rec, small_lat = [], []
        for flt in small:
            for vec in b.qvecs:
                r, (g, t) = b.numpy.dense(vec, K, flt), b.timed(q.dense, vec, K, flt)
                small_rec.append(tie_recall(r, g)), small_lat.append(t)
        out[label] = {"dense_same_order": res["dense_same_order"], "dense_same_set": res["dense_same_set"],
                      "sparse_same_order": res["sparse_same_order"],
                      "mean_recall@50": round(float(np.mean(res["recall"])), 4), "min_recall@50": min(res["recall"]),
                      "mean_tie_recall@50": round(float(np.mean(res["tie"])), 4), "min_tie_recall@50": min(res["tie"]),
                      "numpy_masked": ms(res["lat_n"]), "qdrant": ms(res["lat_q"]),
                      "one_larc_edition": {"filters": [f.to_dict() for f in small],
                                           "rows": [int(b.numpy.mask(f).sum()) for f in small],
                                           "mean_tie_recall@50": round(float(np.mean(small_rec)), 4),
                                           "min_tie_recall@50": min(small_rec), **ms(small_lat)}}
    return out


def updates(b: Bench) -> dict:
    """Q5: IDF-modifier BM25 vs baked (parity), then add and delete one document without a rebuild."""
    cfg = replace(b.cfg, bm25="idf_modifier")
    indexer.build(cfg, client=b.client, index=b.index)
    baked, idf = b.qdrant(), b.qdrant(bm25="idf_modifier")
    rows = []
    for question in b.questions:
        a, g = baked.sparse(question["question"], K), idf.sparse(question["question"], K)
        rows.append({"id": question["id"], **compare(a, g), "tie": tie_explained(a, g, 1e-3)})
    fused_same = sum([i for i, _ in hybrid(baked, v, q["question"], 20)] == [i for i, _ in hybrid(idf, v, q["question"], 20)]
                     for q, v in zip(b.questions, b.qvecs))
    out = {"sparse_top50_same_order": sum(r["same_order"] for r in rows),
           "sparse_top50_same_set": sum(r["same_set"] for r in rows),
           "sparse_diffs_near_ties": sum(r["tie"] for r in rows if not r["same_order"]),
           "max_score_diff": max(r["max_score_diff"] for r in rows), "fused_top20_same_order": fused_same,
           "differ": [r["id"] for r in rows if not r["same_order"]]}

    # add one new document (a made-up rule text with a nonsense term) to the idf collection, search, delete
    new_id, term = len(b.numpy.chunks) + 1000, "zorblaxing"
    _, bm25, _ = b.index
    text = f"{term} service rule: the {term} toss must be visible"
    tf = {}
    for t in bm25.analyze(text):
        tf[t] = tf.get(t, 0) + 1
    known = {bm25.vocab[t]: n for t, n in tf.items() if t in bm25.vocab}
    new_term_id = bm25.weights.shape[1] + 7  # a term id the index has never seen
    dl = sum(tf.values())
    sat = lambda n: n * (bm25.k1 + 1) / (n + bm25.k1 * (1 - bm25.b + bm25.b * dl / bm25.avgdl))  # avgdl fixed at build
    idx = sorted(known) + [new_term_id]
    vals = [sat(known[i]) for i in sorted(known)] + [sat(tf[term])]
    vec = np.random.default_rng(0).normal(size=len(b.qvecs[0])).astype(np.float32)
    vec /= np.linalg.norm(vec)
    t0 = time.perf_counter()
    b.client.upsert(cfg.collection_name, [models.PointStruct(
        id=new_id, vector={indexer.DENSE: vec.tolist(), indexer.SPARSE: models.SparseVector(indices=idx, values=vals)},
        payload={"source": "rulebook", "edition": "", "group": "", "kind": "section", "chunk": {"chunk_id": "new#c0"}})],
        wait=True)
    upsert_s = time.perf_counter() - t0
    q = models.SparseVector(indices=[new_term_id], values=[1.0])
    hit = b.client.query_points(cfg.collection_name, query=q, using=indexer.SPARSE, limit=1).points
    dense_hit = b.client.query_points(cfg.collection_name, query=vec.tolist(), using=indexer.DENSE, limit=1).points
    t0 = time.perf_counter()
    b.client.delete(cfg.collection_name, points_selector=models.PointIdsList(points=[new_id]), wait=True)
    delete_s = time.perf_counter() - t0
    after = b.client.query_points(cfg.collection_name, query=q, using=indexer.SPARSE, limit=1).points
    out["update"] = {"upsert_ms": round(1000 * upsert_s, 1), "found_by_new_term": bool(hit and hit[0].id == new_id),
                     "new_term_score": hit[0].score if hit else None,
                     "expected_score_idf_x_tf": float(np.log1p((len(b.numpy.chunks) + 1 - 1 + 0.5) / 1.5) * sat(tf[term])),
                     "found_by_dense": bool(dense_hit and dense_hit[0].id == new_id),
                     "delete_ms": round(1000 * delete_s, 1), "gone_after_delete": not after or after[0].id != new_id,
                     "points_after": b.client.count(cfg.collection_name, exact=True).count}
    return out


EXPERIMENTS = {"parity": parity, "hnsw": hnsw, "fusion": fusion, "quant": quant, "filters": filters, "updates": updates}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("experiments", nargs="+", choices=list(EXPERIMENTS))
    args = ap.parse_args()
    b = Bench()
    OUT.mkdir(parents=True, exist_ok=True)
    for name in args.experiments:
        res = EXPERIMENTS[name](b)
        res = {"container_mem_mib": container_mem_mib(), **res}
        (OUT / f"{name}.json").write_text(json.dumps(res, indent=1, default=str))
        print(f"== {name}")
        print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1, default=str))


if __name__ == "__main__":
    main()
