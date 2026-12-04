"""Download every PDF in sources.py into data/raw/<source>/ with a provenance manifest.

Run:  uv run python -m rag_lab.ingestion.sources.download_pdfs
Re-running is safe: files already on disk are skipped.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx

from rag_lab.core.paths import DATA
from rag_lab.ingestion.sources.sources import ALL_PDFS, PdfSource

RAW = DATA / "raw"
HEADERS = {"User-Agent": "rag-lab-learning/0.1 (personal RAG study project)"}


def target_path(src: PdfSource) -> Path:
    return RAW / src.source / f"{src.source}_{src.edition}.pdf"


def download(client: httpx.Client, src: PdfSource) -> dict:
    path = target_path(src)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        resp = client.get(src.url)
        resp.raise_for_status()
        if not resp.content.startswith(b"%PDF"):
            raise ValueError(f"{src.url} did not return a PDF")
        path.write_bytes(resp.content)
    data = path.read_bytes()
    return {
        "path": str(path.relative_to(RAW.parent.parent)),
        "source": src.source,
        "edition": src.edition,
        "year": src.year,
        "publisher": src.publisher,
        "url": src.url,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def main() -> None:
    records = []
    with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=60) as client:
        for src in ALL_PDFS:
            try:
                rec = download(client, src)
                records.append(rec)
                print(f"ok   {rec['path']}  ({rec['bytes'] / 1e6:.1f} MB)")
            except Exception as exc:  # keep going; report failures at the end
                print(f"FAIL {src.source} {src.edition}: {exc}")
    manifest = RAW / "pdf_manifest.jsonl"
    manifest.write_text("".join(json.dumps(r) + "\n" for r in records))
    print(f"\n{len(records)}/{len(ALL_PDFS)} PDFs -> {manifest}")


if __name__ == "__main__":
    main()
