"""Download r/tabletennis posts and comments from the Arctic Shift Reddit archive.

Arctic Shift (https://arctic-shift.photon-reddit.com) serves the public Reddit
archive through an API. We page forward in time (100 items per request), append
to JSONL, and resume from the newest timestamp on disk if the run is interrupted.

Run:
  uv run python -m rag_lab.ingestion.sources.reddit posts
  uv run python -m rag_lab.ingestion.sources.reddit comments --after 2023-01-01
Output: data/raw/reddit/{posts,comments}.jsonl
"""

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from rag_lab.core.paths import DATA

API = "https://arctic-shift.photon-reddit.com/api"
HEADERS = {"User-Agent": "rag-lab-learning/0.1 (personal RAG study project)"}
OUT = DATA / "raw" / "reddit"
SUBREDDIT = "tabletennis"
FIELDS = {
    "posts": "id,created_utc,author,title,selftext,score,num_comments,link_flair_text,url",
    "comments": "id,link_id,parent_id,created_utc,author,body,score",
}
MIN_INTERVAL = 1.0  # seconds between requests; this is a free community service


def last_state(path: Path) -> tuple[int | None, set[str]]:
    """Newest created_utc on disk, plus the ids sharing that timestamp (for dedupe)."""
    if not path.exists() or path.stat().st_size == 0:
        return None, set()
    start = max(0, path.stat().st_size - 200_000)
    with open(path, "rb") as f:
        f.seek(start)
        lines = f.read().decode(errors="ignore").splitlines()
    if start > 0:
        lines = lines[1:]  # first line is probably cut in half by the seek
    tail = [json.loads(l) for l in lines if l.strip()]
    last_ts = tail[-1]["created_utc"]
    return last_ts, {r["id"] for r in tail if r["created_utc"] == last_ts}


def fetch(client: httpx.Client, kind: str, after: int | str) -> list[dict]:
    params = {"subreddit": SUBREDDIT, "after": after, "sort": "asc", "limit": 100, "fields": FIELDS[kind]}
    for attempt in range(8):
        try:
            resp = client.get(f"{API}/{kind}/search", params=params)
        except httpx.TransportError:
            time.sleep(10 * (attempt + 1))
            continue
        if resp.status_code in (422, 429, 500, 502, 503, 504):  # 422 = "Timeout. Maybe slow down"
            time.sleep(min(10 * 2**attempt, 300))
            continue
        resp.raise_for_status()
        body = resp.json()
        if body.get("error"):  # e.g. "Timeout. Maybe slow down a bit"
            time.sleep(min(10 * 2**attempt, 300))
            continue
        return body["data"]
    raise RuntimeError(f"giving up at after={after}")


def run(kind: str, after: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{kind}.jsonl"
    last_ts, seen = last_state(path)
    cursor: int | str = last_ts if last_ts is not None else after
    total = sum(1 for _ in open(path)) if path.exists() else 0
    print(f"{kind}: resuming with {total} on disk, after={cursor}")

    with httpx.Client(headers=HEADERS, timeout=90) as client, open(path, "a") as f:
        while True:
            t0 = time.monotonic()
            batch = [r for r in fetch(client, kind, cursor) if r["id"] not in seen]
            if not batch:
                break
            for r in batch:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            total += len(batch)
            new_ts = batch[-1]["created_utc"]
            seen = {r["id"] for r in batch if r["created_utc"] == new_ts} | (seen if new_ts == cursor else set())
            cursor = new_ts
            day = datetime.fromtimestamp(new_ts, timezone.utc).date()
            print(f"{kind}: {total:>8} items, up to {day}", flush=True)
            time.sleep(max(0.0, MIN_INTERVAL - (time.monotonic() - t0)))
    print(f"{kind}: done, {total} items -> {path}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["posts", "comments"])
    ap.add_argument("--after", default="2010-01-01", help="start date (ignored when resuming)")
    args = ap.parse_args()
    run(args.kind, args.after)


if __name__ == "__main__":
    main()
