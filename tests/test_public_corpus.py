import csv
import json
from hashlib import sha256

import pytest

from enterprise_agent.rag.github_docs import ARTICLES, MANIFEST, ORIGIN, PROCESSED, RAW_DIR, clean_article
from scripts.prepare_corpus import prepare


def test_rendered_article_preserves_platform_scope_code_and_visible_ui_text():
    example = (
        '# Example\n<div class="ghd-tool windows">\n'
        'Open <span class="platform-windows">Git Bash</span>.\n'
        'Click **<svg class="octicon octicon-gear"><path d="0"></path></svg> Settings**.\n'
        '   ```shell\n   echo "<div>"\n   ```\n</div>\n'
    )
    title, text = clean_article(example.encode())
    assert title == "Example"
    assert "**Windows instructions**" in text and "**End of Windows instructions**" in text
    assert "Git Bash (Windows)" in text and "**Settings**" in text
    assert '   ```shell\n   echo "<div>"\n   ```' in text


@pytest.mark.parametrize("text", [
    "Missing title", "# Title\n", "# Title\n{% data x %}", "# Title\n{{ unresolved }}",
    "# Title\n<nav>Next</nav>", '# Title\n<div class="ghd-tool mac">\nOpen Terminal.',
    "# Title\n</div>", "# Title\n```sh\ncommand\n",
])
def test_incomplete_or_unrendered_article_is_rejected(text):
    with pytest.raises(ValueError):
        clean_article(text.encode())


@pytest.fixture
def offline_corpus(tmp_path):
    raw = tmp_path / RAW_DIR
    raw.mkdir(parents=True)
    for path in ARTICLES:
        slug = path.rsplit("/", 1)[1]
        data = f"# {slug}\n\nA local test body.\n".encode()
        (raw / f"{slug}.md").write_bytes(data)
        final_path = "/en/pull-requests/reference/merge-conflicts" if slug == "about-merge-conflicts" else path
        receipt = dict(url=ORIGIN + path, final_url=ORIGIN + final_path, status=200,
                       content_type="text/markdown", retrieved_at="2026-11-28T00:00:00+00:00",
                       raw_sha256=sha256(data).hexdigest())
        (raw / f"{slug}.json").write_text(json.dumps(receipt), encoding="utf-8")
    prepare(tmp_path)
    return tmp_path


def test_rebuild_is_repeatable_and_preserves_the_reviewed_timestamp(offline_corpus):
    root = offline_corpus
    first = (root / PROCESSED).read_bytes()
    receipt = root / RAW_DIR / "about-ssh.json"
    record = json.loads(receipt.read_text())
    record["retrieved_at"] = "2026-11-29T00:00:00+00:00"
    receipt.write_text(json.dumps(record))
    prepare(root)
    prepare(root, check=True)
    assert (root / PROCESSED).read_bytes() == first
    with (root / MANIFEST).open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 8
    assert rows[-1]["url"] != rows[-1]["final_url"]


def test_raw_change_fails_without_replacing_snapshot(offline_corpus):
    root = offline_corpus
    first = (root / PROCESSED).read_bytes()
    (root / RAW_DIR / "about-ssh.md").write_bytes(b"unreviewed revision")
    with pytest.raises(ValueError, match="Invalid source identity"):
        prepare(root)
    assert (root / PROCESSED).read_bytes() == first


def test_verification_detects_processed_drift(offline_corpus):
    (offline_corpus / PROCESSED).write_bytes(b"{}\n")
    with pytest.raises(ValueError, match="Processed JSONL differs"):
        prepare(offline_corpus, check=True)
