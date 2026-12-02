"""Build or verify the frozen M1.2 corpus from local receipts and raw article bytes."""

import argparse
import csv
import io
import json
import sys
from dataclasses import asdict
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from enterprise_agent.rag.github_docs import ARTICLES, MANIFEST, ORIGIN, PROCESSED, RAW_DIR, clean_article, save_bytes
from enterprise_agent.rag.loader import DocumentRecord


ROOT = Path(__file__).resolve().parents[1]


def prepare(root: Path, *, check: bool = False) -> None:
    manifest = root / MANIFEST
    old_rows = []
    if manifest.exists():
        with manifest.open(encoding="utf-8", newline="") as stream:
            old_rows = list(csv.DictReader(stream))
    elif check:
        raise ValueError("Frozen manifest is missing.")
    dates = {row["url"]: row["retrieved_at"] for row in old_rows}
    rows, docs = [], []
    for path, category in ARTICLES.items():
        slug = path.rsplit("/", 1)[1]
        raw_file = RAW_DIR / f"{slug}.md"
        receipt = json.loads((root / raw_file.with_suffix(".json")).read_text(encoding="utf-8"))
        data = (root / raw_file).read_bytes()
        raw_hash = sha256(data).hexdigest()
        url, canonical = receipt["url"], receipt["final_url"]
        expected_path = "/en/pull-requests/reference/merge-conflicts" if slug == "about-merge-conflicts" else path
        if (raw_hash != receipt["raw_sha256"] or url != ORIGIN + path or canonical != ORIGIN + expected_path
                or receipt["status"] != 200 or receipt["content_type"] != "text/markdown"):
            raise ValueError(f"Invalid source identity, hash or HTTP receipt for {slug}.")
        # A restore may fetch the same bytes later. Preserve the originally reviewed timestamp.
        observed = receipt["retrieved_at"]
        captured = dates.get(url, observed)
        if any(datetime.fromisoformat(t).utcoffset() != timedelta(0) for t in (observed, captured)):
            raise ValueError(f"Expected a UTC capture time for {slug}.")
        title, content = clean_article(data)
        doc = DocumentRecord(
            doc_id=f"ghdocs-{expected_path.rsplit('/', 1)[1]}", title=title, content=content,
            category=category, source_path=urlsplit(canonical).path, source_url=canonical,
            revision=f"sha256:{raw_hash}", content_sha256=sha256(content.encode()).hexdigest(),
            license="CC-BY-4.0", provenance="public_document", retrieved_at=captured,
        )
        docs.append(doc)
        rows.append(dict(
            doc_id=doc.doc_id, title=title, repo="github/docs", source_path=doc.source_path,
            url=url, final_url=canonical, revision=doc.revision, language=doc.language,
            category=category, license=doc.license, retrieved_at=captured, status="200",
            content_type=receipt["content_type"], raw_path=raw_file.as_posix(),
            raw_sha256=raw_hash, content_sha256=doc.content_sha256,
        ))
    for key in ("doc_id", "final_url", "raw_sha256", "content_sha256"):
        if len({r[key] for r in rows}) != len(rows):
            raise ValueError(f"Duplicate {key} in the proposed corpus.")
    if manifest.exists() and old_rows != rows:
        raise ValueError("Computed source records differ from the frozen manifest.")
    serialized = "".join(json.dumps(asdict(doc), ensure_ascii=False) + "\n" for doc in docs).encode()
    output = root / PROCESSED
    if check:
        if output.read_bytes() != serialized:
            raise ValueError("Processed JSONL differs from the verified raw snapshot.")
    else:
        if not manifest.exists():
            stream = io.StringIO(newline="")
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            save_bytes(manifest, stream.getvalue().encode())
        save_bytes(output, serialized)
    print(f"{len(docs)} articles | {sum(len(d.content) for d in docs)} characters | "
          f"JSONL SHA-256 {sha256(serialized).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify existing output without writing.")
    try:
        prepare(ROOT, check=parser.parse_args().check)
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"Corpus preparation failed: {exc}")
