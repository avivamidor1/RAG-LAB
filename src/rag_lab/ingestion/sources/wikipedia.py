"""Pull every article under English Wikipedia's "Table tennis" category tree.

  1. Article titles: one request to PetScan (a Wikimedia community tool that
     resolves a whole category tree). Walking the tree ourselves through the
     MediaWiki API costs hundreds of requests, and Wikipedia rate-limits clients
     without contact details in their User-Agent to ~1 request per 25 s.
  2. Raw wikitext: MediaWiki API, 50 titles per request, honouring Retry-After.

We keep wikitext (not plain text) on purpose: it preserves section headings,
infoboxes and category links, which later become chunk boundaries and metadata.
The tree includes off-topic pages (Pong, Forrest Gump, arenas). We keep them:
real corpora contain distractors, and retrieval has to cope.

Run:  uv run python -m rag_lab.ingestion.sources.wikipedia [--depth 3]
Output: data/raw/wikipedia/articles.jsonl  (resumable: skips titles already saved)
"""

import argparse
import json
import time
from pathlib import Path

import httpx
from tqdm import tqdm

from rag_lab.core.paths import DATA

API = "https://en.wikipedia.org/w/api.php"
PETSCAN = "https://petscan.wmcloud.org/"
HEADERS = {"User-Agent": "rag-lab-learning/0.1 (personal RAG study project)"}
OUT = DATA / "raw" / "wikipedia"
MIN_INTERVAL = 1.0


def article_titles(client: httpx.Client, depth: int) -> list[str]:
    resp = client.get(PETSCAN, timeout=180, params={
        "language": "en", "project": "wikipedia", "categories": "Table tennis",
        "depth": depth, "ns[0]": 1, "format": "json", "doit": 1,
    })
    resp.raise_for_status()
    return sorted(r["title"].replace("_", " ") for r in resp.json()["*"][0]["a"]["*"])


def api_get(client: httpx.Client, params: dict) -> dict:
    params = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    for attempt in range(10):
        resp = client.get(API, params=params)
        if resp.status_code == 429:
            time.sleep(float(resp.headers.get("Retry-After") or 30) + 1)
            continue
        resp.raise_for_status()
        data = resp.json()
        if data.get("error", {}).get("code") == "maxlag":
            time.sleep(5)
            continue
        time.sleep(MIN_INTERVAL)
        return data
    raise RuntimeError("Wikipedia API kept refusing")


def fetch_wikitext(client: httpx.Client, titles: list[str]) -> list[dict]:
    data = api_get(client, {
        "action": "query", "prop": "revisions|info", "rvprop": "content|timestamp",
        "rvslots": "main", "inprop": "url", "titles": "|".join(titles),
    })
    pages = []
    for p in data["query"]["pages"]:
        if p.get("missing") or "revisions" not in p:
            continue
        rev = p["revisions"][0]
        pages.append({
            "pageid": p["pageid"], "title": p["title"], "url": p["fullurl"],
            "last_edited": rev["timestamp"], "wikitext": rev["slots"]["main"]["content"],
        })
    return pages


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--depth", type=int, default=3)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "articles.jsonl"
    done = {json.loads(l)["title"] for l in open(path)} if path.exists() else set()

    with httpx.Client(headers=HEADERS, timeout=60, follow_redirects=True) as client:
        titles = [t for t in article_titles(client, args.depth) if t not in done]
        print(f"{len(done)} already saved, {len(titles)} to fetch", flush=True)
        with open(path, "a") as f:
            for i in tqdm(range(0, len(titles), 50), desc="wikitext", unit="batch"):
                for page in fetch_wikitext(client, titles[i : i + 50]):
                    f.write(json.dumps(page, ensure_ascii=False) + "\n")
                f.flush()


if __name__ == "__main__":
    main()
