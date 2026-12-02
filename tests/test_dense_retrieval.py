import json
from dataclasses import replace
from pathlib import Path

import pytest

from enterprise_agent.rag import index
from enterprise_agent.rag.chunker import ChunkConfig, split_document
from enterprise_agent.rag.embeddings import verify_asset
from enterprise_agent.rag.loader import load_fixtures
from scripts.review_retrieval import score


def test_model_token_offsets_bound_body_and_keep_exact_source_slices():
    fixture_dir = Path(__file__).resolve().parents[1] / "data/fixtures"
    doc = replace(load_fixtures(fixture_dir)[-1], content="abcdefgh")
    def offsets(text):
        return [(i, i + 1) for i in range(len(text))]
    chunks = list(split_document(doc, ChunkConfig(4, 1), offsets=offsets, splitter_version="char-test"))
    assert [c.text for c in chunks] == ["abcd", "defg", "gh"]
    assert all(c.text == doc.content[c.char_start:c.char_end] for c in chunks)
    assert chunks[0].chunk_id != next(split_document(doc, ChunkConfig(4, 1))).chunk_id


def test_missing_model_is_an_explicit_offline_error(tmp_path):
    with pytest.raises(ValueError, match="Missing model asset"):
        verify_asset(tmp_path / "missing", "onnx/model_int8.onnx")


def test_corpus_drift_rejected_before_opening_index(tmp_path):
    source = tmp_path / index.PROCESSED
    source.parent.mkdir(parents=True)
    source.write_text("{}\n")
    with pytest.raises(ValueError, match="Corpus changed"):
        index.index_profile(tmp_path)


def test_wrong_model_profile_rejected_before_chroma_opens(tmp_path, monkeypatch):
    target = tmp_path / index.INDEX_DIR
    target.mkdir(parents=True)
    (target / "chroma.sqlite3").touch()
    (target / "manifest.json").write_text(json.dumps({"profile": {"model": "old"}}))
    monkeypatch.setattr(index, "index_profile", lambda root: {"model": "new"})
    with pytest.raises(ValueError, match="Index profile mismatch"), index.open_index(tmp_path):
        pytest.fail("Opened an incompatible collection")


@pytest.mark.parametrize("query,k", [("", 5), ("q" * 4001, 5), ("question", 0), ("question", 21)])
def test_invalid_query_rejected_before_embedding(query, k):
    with pytest.raises(ValueError, match="nonempty query"):
        index.search(None, None, query, k)


def test_document_hit_does_not_credit_a_different_passage():
    hits = [{"rank": 1, "doc_id": "a", "start": 0, "end": 20},
            {"rank": 2, "doc_id": "b", "start": 0, "end": 20}]
    case = {"expected_doc_ids": ["a", "b"], "evidence": [
        {"doc_id": "a", "char_start": 18, "char_end": 21, "quote": "abc"},
        {"doc_id": "b", "char_start": 3, "char_end": 7, "quote": "text"}]}
    scores = score(hits, case)
    assert scores["gold_doc_ranks"] == {"a": 1, "b": 2}
    assert [e["rank"] for e in scores["evidence_ranks"]] == [None, 2]
    assert score(hits, {"expected_doc_ids": [], "evidence": []})["gold_doc_ranks"] == {}
