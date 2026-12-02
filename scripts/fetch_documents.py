"""Acquire the eight approved articles. Existing raw bytes must match the frozen manifest."""

import csv
import json
import sys
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from enterprise_agent.rag.github_docs import ARTICLES, MANIFEST, ORIGIN, RAW_DIR, save_bytes


ROOT = Path(__file__).resolve().parents[1]


class DocsRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if (url.scheme, url.netloc) != ("https", "docs.github.com"):
            raise ValueError("Redirect left the approved GitHub Docs origin.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch() -> int:
    raw = ROOT / RAW_DIR
    raw.mkdir(parents=True, exist_ok=True)
    pins = {}
    if (ROOT / MANIFEST).exists():
        with (ROOT / MANIFEST).open(encoding="utf-8", newline="") as stream:
            pins = {r["url"]: r for r in csv.DictReader(stream)}
        if set(pins) != {ORIGIN + path for path in ARTICLES}:
            raise ValueError("Frozen manifest differs from the acquisition whitelist.")
    opener = build_opener(DocsRedirects)
    failures = 0
    for path in ARTICLES:
        url = ORIGIN + path
        slug = path.rsplit("/", 1)[1]
        target = raw / f"{slug}.md"
        receipt = raw / f"{slug}.json"
        try:
            if target.exists() and receipt.exists():
                record = json.loads(receipt.read_text(encoding="utf-8"))
                digest = sha256(target.read_bytes()).hexdigest()
                if (record["url"] != url or digest != record["raw_sha256"]
                        or (pins and pins[url]["raw_sha256"] != digest)):
                    raise ValueError("Cached source or receipt differs from its recorded identity.")
                print(f"CACHED {slug}")
                continue
            request = Request(url, headers={"Accept": "text/markdown", "User-Agent": "M1.2-corpus-review/1"})
            with opener.open(request, timeout=20) as response:
                media = response.headers.get_content_type()
                data = response.read(256 * 1024 + 1)
                if response.status != 200 or media != "text/markdown" or len(data) > 256 * 1024:
                    raise ValueError(f"Unexpected response: HTTP {response.status}, {media}, {len(data)} bytes")
                record = dict(url=url, final_url=response.geturl(), status=response.status,
                              content_type=media, retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                              raw_sha256=sha256(data).hexdigest())
            if pins and record["raw_sha256"] != pins[url]["raw_sha256"]:
                raise ValueError("Upstream changed since review. The frozen snapshot was not replaced.")
            if target.exists() and target.read_bytes() != data:
                raise ValueError("Existing raw file differs from this response.")
            save_bytes(target, data)
            save_bytes(receipt, (json.dumps(record, indent=2) + "\n").encode())
            print(f"HTTP 200 {slug} {len(data)} bytes", flush=True)
        except (OSError, ValueError, KeyError) as exc:
            print(f"FAILED {slug}: {exc}", file=sys.stderr, flush=True)
            failures += 1
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(fetch())
