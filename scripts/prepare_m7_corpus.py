"""Rebuild the V2 research corpus from a pinned local Git manual distribution."""

import argparse
import json
import re
from dataclasses import asdict
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path

from enterprise_agent.rag.chunker import split_document
from enterprise_agent.rag.loader import DocumentRecord


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/manifests/m7_git_manuals.json"
OUTPUT = ROOT / "data/processed/m7_git_manuals.jsonl"
NAMES = """add am apply archive bisect blame branch bundle cat-file check-attr check-ignore
check-mailmap check-ref-format checkout checkout-index cherry cherry-pick clean clone commit
commit-graph commit-tree config count-objects credential credential-cache credential-store
describe diff diff-files diff-index diff-tree difftool fast-export fast-import fetch fmt-merge-msg
for-each-ref format-patch fsck gc grep hash-object help init interpret-trailers log ls-files
ls-remote ls-tree mailinfo mailsplit maintenance merge merge-base merge-file merge-index
mergetool mktag mktree multi-pack-index mv name-rev notes pack-objects pack-refs patch-id prune
pull push range-diff read-tree rebase reflog remote repack replace request-pull rerere reset
restore rev-list rev-parse revert rm shortlog show show-branch show-ref sparse-checkout stash
status submodule switch symbolic-ref tag unpack-objects update-index update-ref var verify-commit
verify-pack verify-tag worktree write-tree""".split()


class ManualText(HTMLParser):
    """Keep manual body structure and literal preformatted examples, dropping page chrome."""

    blocks = {"h1", "h2", "h3", "h4", "p", "li", "dt", "dd", "tr", "pre", "br"}

    def __init__(self):
        super().__init__()
        self.active = False
        self.pre = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        section = dict(attrs).get("id")
        if section in {"header", "content", "footer"}:
            self.active = section != "footer"
        if self.active and tag in self.blocks:
            self.parts.append("\n")
            if tag in {"h1", "h2", "h3", "h4"}:
                self.parts.append("#" * int(tag[1]) + " ")
            elif tag == "pre":
                self.parts.append("```\n")
                self.pre = True
        if self.active and tag == "td":
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if self.active and tag == "pre":
            self.pre = False
            self.parts.append("\n```")
        if self.active and tag in self.blocks:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.active:
            self.parts.append(data if self.pre else re.sub(r"\s+", " ", data))

    def text(self):
        return "\n".join(line.rstrip() for line in "".join(self.parts).splitlines() if line.strip()) + "\n"


def digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manual-dir", type=Path, required=True)
    parser.add_argument("--license-file", type=Path, required=True)
    parser.add_argument("--revision", required=True, help="Version of the manual distribution")
    args = parser.parse_args()
    license_bytes = args.license_file.read_bytes()
    if b"GNU GENERAL PUBLIC LICENSE" not in license_bytes or b"Version 2, June 1991" not in license_bytes:
        parser.error("Expected the Git distribution's GPL version 2 license")
    rows, docs = [], []
    seen = set()
    for name in NAMES:
        stem = "git-" + name
        file = args.manual_dir / (stem + ".html")
        raw = file.read_bytes()
        html = ManualText()
        html.feed(raw.decode("utf-8-sig"))
        html.close()
        content = html.text()
        content_hash = digest(content.encode())
        if "# " + stem + "(1)" not in content or "## DESCRIPTION" not in content or content_hash in seen:
            raise ValueError(f"Invalid or duplicate manual: {file.name}")
        seen.add(content_hash)
        doc = DocumentRecord(doc_id=stem, title=stem, category="git", content=content,
                             revision=args.revision, license="GPL-2.0 (Git distribution)",
                             source_path=file.name, source_url="https://git-scm.com/docs/" + stem,
                             provenance="git_release_manual", content_sha256=content_hash)
        chunks = sum(1 for _ in split_document(doc))
        docs.append(asdict(doc))
        rows.append({k: v for k, v in asdict(doc).items() if k not in {"content", "retrieved_at"}} |
                    {"raw_sha256": digest(raw), "lexical_chunks": chunks})
    manifest = {"revision": args.revision, "license_sha256": digest(license_bytes),
                "splitter": "atx-lexical-v1/384/64", "documents": rows}
    # Validate every article before replacing any prior corpus.
    if MANIFEST.exists() and json.loads(MANIFEST.read_text(encoding="utf-8")) != manifest:
        raise ValueError("Installed manuals differ from the pinned M7 manifest")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUTPUT.with_suffix(".tmp")
    tmp.write_bytes("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in docs).encode())
    tmp.replace(OUTPUT)
    if not MANIFEST.exists():
        MANIFEST.write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
    print(f"{len(docs)} Git manuals, {sum(r['lexical_chunks'] for r in rows)} lexical chunks")


if __name__ == "__main__":
    main()
