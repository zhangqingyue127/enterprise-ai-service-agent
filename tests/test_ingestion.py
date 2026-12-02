import hashlib
import json
from pathlib import Path

import pytest

from enterprise_agent.cli import main
from enterprise_agent.rag.chunker import ChunkConfig, map_citations, split_document
from enterprise_agent.rag.loader import load_fixtures


FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures"


def write_manifest(directory, *names, digest="0" * 64, revision="fixture-v1"):
    entries = [
        {
            "filename": name, "title": "Review note", "category": "git",
            "license": "Project-authored for local testing.", "revision": revision,
            "content_sha256": digest,
        } for name in names
    ]
    (directory / "manifest.json").write_text(json.dumps(entries), encoding="utf-8")


def load_sample(directory, text, name="sample.txt"):
    path = directory / name
    path.write_bytes(text.encode("utf-8"))
    digest = hashlib.sha256(path.read_text(encoding="utf-8-sig").encode("utf-8")).hexdigest()
    write_manifest(directory, name, digest=digest)
    return load_fixtures(directory)[0]


def test_fixture_metadata_and_normalized_offsets():
    documents = load_fixtures(FIXTURES)
    assert {doc.category for doc in documents} == {"access", "python_env", "git"}
    assert len({doc.doc_id for doc in documents}) == len(documents) == 3
    ids = []
    for doc in documents:
        assert doc.provenance == "synthetic_policy" and doc.language == "en"
        assert doc.retrieved_at is None and "Project-authored" in doc.license
        assert doc.source_url == (FIXTURES / doc.source_path).as_uri()
        assert doc.content_sha256 == hashlib.sha256(doc.content.encode("utf-8")).hexdigest()
        chunks = list(split_document(doc))
        for index, chunk in enumerate(chunks):
            assert chunk.ordinal == index and chunk.doc_id == doc.doc_id
            assert chunk.text == doc.content[chunk.char_start:chunk.char_end]
            assert chunk.section_path and 0 < chunk.token_count <= 384
            assert (chunk.revision, chunk.source_url) == (doc.revision, doc.source_url)
            assert (chunk.page_start, chunk.page_end) == (None, None)
            ids.append(chunk.chunk_id)
    assert len(set(ids)) == len(ids)


def test_line_endings_bom_and_location_do_not_change_ids(tmp_path):
    first = load_sample(tmp_path, "\ufeffCafé\r\nA second line.\r\n")
    moved = tmp_path / "copy"
    moved.mkdir()
    second = load_sample(moved, "Café\nA second line.\n")
    assert first.doc_id == second.doc_id
    assert first.revision == second.revision
    assert first.source_url != second.source_url
    assert [c.chunk_id for c in split_document(first)] == [c.chunk_id for c in split_document(second)]


def test_content_config_and_source_identity_have_distinct_effects(tmp_path):
    first = load_sample(tmp_path, "A short note.")
    revised = load_sample(tmp_path, "A revised note.")
    renamed = load_sample(tmp_path, revised.content, name="renamed.txt")
    assert first.doc_id == revised.doc_id != renamed.doc_id
    assert first.content_sha256 != revised.content_sha256 == renamed.content_sha256
    write_manifest(tmp_path, renamed.source_path, digest=renamed.content_sha256, revision="fixture-v2")
    revision_only = load_fixtures(tmp_path)[0]
    ids = {
        next(split_document(first)).chunk_id,
        next(split_document(revised)).chunk_id,
        next(split_document(renamed)).chunk_id,
        next(split_document(revision_only)).chunk_id,
        next(split_document(first, ChunkConfig(384, 0))).chunk_id,
        next(split_document(first, ChunkConfig(256, 64))).chunk_id,
    }
    assert len(ids) == 6


@pytest.mark.parametrize("size,overlap", [(0, 0), (3, -1), (3, 3), (3, 4)])
def test_invalid_chunk_budgets(size, overlap):
    with pytest.raises(ValueError, match="overlap"):
        ChunkConfig(size, overlap)


def test_lexical_windows_preserve_punctuation_unicode_and_overlap(tmp_path):
    doc = load_sample(tmp_path, "Café!  one.two\nthree/four")
    chunks = list(split_document(doc, ChunkConfig(4, 1)))
    assert [(c.text, c.token_count) for c in chunks] == [
        ("Café!  one.", 4), (".two\nthree/", 4), ("/four", 2),
    ]
    assert all(c.text == doc.content[c.char_start:c.char_end] for c in chunks)


def test_markdown_hierarchy_and_fenced_code(tmp_path):
    text = "# First\n## Details\n~~~python\n# comment\n~~~\n### Step\nBody.\n## Next\nDone."
    doc = load_sample(tmp_path, text, name="sample.md")
    chunks = list(split_document(doc))
    assert [c.section_path for c in chunks] == [
        ("First", "Details"), ("First", "Details", "Step"), ("First", "Next"),
    ]
    assert chunks[0].text == "~~~python\n# comment\n~~~"
    assert [c.text for c in chunks[1:]] == ["Body.", "Done."]


def test_plain_text_hash_is_literal_and_exact_fit_does_not_add_a_tail(tmp_path):
    doc = load_sample(tmp_path, "# literal")
    chunks = list(split_document(doc, ChunkConfig(2, 1)))
    assert [(c.text, c.section_path) for c in chunks] == [("# literal", ("Review note",))]


def test_source_labels_resolve_only_the_selected_evidence():
    access, python, _ = load_fixtures(FIXTURES)
    owner = next(c for c in split_document(access) if c.section_path[-1] == "Owner decision")
    code = next(c for c in split_document(python) if "print(sys.executable)" in c.text)
    mapping = map_citations([code, owner])
    selected = mapping["[S2]"]
    assert selected.doc_id == access.doc_id
    assert selected.section_path == ("Repository access handoff", "Review access", "Owner decision")
    raw_excerpt = (FIXTURES / access.source_path).read_text(encoding="utf-8")
    assert raw_excerpt[selected.char_start:selected.char_end] == selected.text
    assert selected.text.startswith("The repository owner records an approval")
    assert mapping["[S1]"].chunk_id == code.chunk_id
    with pytest.raises(KeyError):
        _ = mapping["[S3]"]
    assert map_citations([]) == {}


@pytest.mark.parametrize("name", ["../outside.md", "C:/outside.txt", "sample.pdf"])
def test_manifest_accepts_only_local_supported_filenames(tmp_path, name):
    write_manifest(tmp_path, name)
    with pytest.raises(ValueError, match=r"Invalid manifest\.json"):
        load_fixtures(tmp_path)


@pytest.mark.parametrize("data,message", [
    (b"\xff", "Invalid UTF-8"), (b" \r\n", "Empty fixture"), (b"a" * 65_537, "exceeds"),
])
def test_invalid_source_content(tmp_path, data, message):
    write_manifest(tmp_path, "sample.txt")
    (tmp_path / "sample.txt").write_bytes(data)
    with pytest.raises(ValueError, match=message):
        load_fixtures(tmp_path)


def test_invalid_manifests_and_duplicate_content(tmp_path):
    first = load_sample(tmp_path, "Note.\r\n")
    write_manifest(tmp_path, first.source_path, first.source_path, digest=first.content_sha256)
    with pytest.raises(ValueError, match="Duplicate fixture path"):
        load_fixtures(tmp_path)
    write_manifest(tmp_path, first.source_path, "another.md", digest=first.content_sha256)
    with pytest.raises(ValueError, match="Missing or out-of-root"):
        load_fixtures(tmp_path)
    (tmp_path / "another.md").write_text("Note.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate fixture content"):
        load_fixtures(tmp_path)


def test_unrecorded_source_edit_fails_before_chunking(tmp_path):
    doc = load_sample(tmp_path, "This is the recorded revision.")
    (tmp_path / doc.source_path).write_text("A local edit.", encoding="utf-8")
    with pytest.raises(ValueError, match="Content hash differs"):
        load_fixtures(tmp_path)


def test_headings_only_rejected_at_cli(tmp_path, capsys):
    load_sample(tmp_path, "# Title\n## Empty\n", name="sample.md")
    assert main(["inspect-fixtures", "--fixtures-dir", str(tmp_path)]) == 1
    captured = capsys.readouterr()
    assert "No section body" in captured.err and captured.out == ""


def test_cli_preview_is_repeatable_outside_project(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    args = ["inspect-fixtures", "--chunk-size", "24", "--overlap", "6"]
    assert main(args) == 0
    first = capsys.readouterr().out
    assert "Synthetic fixtures: 3 | Chunks: 20" in first
    assert "[S2] Checking the active Python interpreter" in first
    assert main(args) == 0 and capsys.readouterr().out == first
