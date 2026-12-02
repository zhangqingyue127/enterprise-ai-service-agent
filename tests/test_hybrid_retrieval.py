import json
from contextlib import nullcontext
from dataclasses import asdict
from hashlib import sha256
from math import log
from types import SimpleNamespace

import pytest

from enterprise_agent.rag import answer, sparse
from enterprise_agent.rag.answer import QAError, RAGService
from enterprise_agent.rag.fusion import reciprocal_rank_fusion
from enterprise_agent.rag.index import fingerprint
from scripts.compare_retrieval import summarize


def chunk(cid, text, category="ssh"):
    return {"chunk_id": cid, "text": text, "section": "", "category": category}


def test_tokenizer_keeps_technical_compounds_and_casefolds():
    words = sparse.tokenize(r"ModuleNotFoundError: Permission denied (PublicKey). ~/.ssh/id_ed25519, C:\Git\config; v3.11.2! --set-url git@github.com")
    for token in ("modulenotfounderror", "permission", "denied", "publickey", "~/.ssh/id_ed25519",
                  "id_ed25519", r"c:\git\config", "v3.11.2", "--set-url", "git@github.com"):
        assert token in words
    assert sparse.tokenize("... ()") == []
    assert sparse.tokenize("SSH, ssh.") == ["ssh", "ssh"]


def test_bm25_idf_saturation_length_and_category():
    index = sparse.BM25Index([chunk("b", "git git git"), chunk("a", "git remote", "git"), chunk("c", "other")])
    hits = index.search("GIT git", 5)
    assert [h["chunk_id"] for h in hits] == ["b", "a"]
    idf = log(1 + 1.5 / 2.5)
    assert hits[0]["score"] == pytest.approx(idf * 3 * 2.2 / (3 + 1.2 * (0.25 + 0.75 * 3 / 2)))
    assert index.search("git", 5, "git")[0]["score"] == hits[1]["score"]
    assert not index.search("git", 5, "unknown")
    assert not index.search("unseen", 5)
    assert [h["chunk_id"] for h in sparse.BM25Index([chunk("b", "ssh"), chunk("a", "ssh")]).search("ssh", 2)] == ["a", "b"]


def test_fusion_uses_ranks_including_missing_branches_and_stable_ties():
    dense = [{"chunk_id": cid, "score_type": "cosine_distance", "score": dist} for cid, dist in [("z", 0.01), ("m", 0.5)]]
    lexical = [{"chunk_id": cid, "score_type": "bm25", "score": score} for cid, score in [("a", 9.0), ("m", 0.2)]]
    top, second, third = reciprocal_rank_fusion(dense, lexical, 5)
    assert (top["chunk_id"], top["dense_rank"], top["bm25_rank"]) == ("m", 2, 2)
    assert (top["score"], top["cosine_distance"], top["bm25_score"]) == (2/62, 0.5, 0.2)
    assert (second["chunk_id"], second["score"], second["dense_rank"]) == ("a", 1/61, None)
    assert (third["chunk_id"], third["rank"], third["bm25_rank"]) == ("z", 3, None)
    assert reciprocal_rank_fusion(dense, [], 1)[0]["chunk_id"] == "z"
    with pytest.raises(ValueError, match="duplicate"):
        reciprocal_rank_fusion(dense * 2, [], 5)


def test_sparse_profile_and_payload_validation(tmp_path, monkeypatch):
    corpus = tmp_path / sparse.PROCESSED
    corpus.parent.mkdir(parents=True)
    corpus.write_bytes(b"frozen")
    digest = sha256(corpus.read_bytes()).hexdigest()
    monkeypatch.setattr(sparse, "CORPUS_SHA", digest)
    dense = {"profile": {"corpus_sha256": digest, "splitter": sparse.SPLITTER, "chunk_config": asdict(sparse.CONFIG)},
             "chunk_count": 1, "chunk_ids_hash": fingerprint(["id"])}
    manifest = tmp_path / sparse.INDEX_DIR / "manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps(dense))
    with pytest.raises(QAError, match="build-sparse"):
        RAGService(tmp_path, strategy="bm25").retrieve_hits("ssh", 5)
    chunks = [chunk("id", "ssh")]
    data = {"chunks": chunks, "chunks_sha256": fingerprint(chunks), "profile": sparse.sparse_profile(dense)}
    path = tmp_path / sparse.SPARSE_FILE
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data))
    service = RAGService(tmp_path, strategy="bm25")
    assert service.retrieve_hits("ssh", 1)[0]["strategy"] == "bm25"
    assert "encoder" not in vars(service)
    corpus.write_bytes(b"changed")
    with pytest.raises(ValueError, match="profile mismatch"):
        sparse.load_sparse(tmp_path)
    corpus.write_bytes(b"frozen")
    path.write_text(json.dumps({**data, "chunks": [chunk("id", "changed")]}))
    with pytest.raises(ValueError, match="passage data"):
        sparse.load_sparse(tmp_path)
    path.write_text(json.dumps({**data, "profile": {**data["profile"], "tokenizer": "old"}}))
    with pytest.raises(ValueError, match="profile mismatch"):
        sparse.load_sparse(tmp_path)


def test_selection_rejects_unimplemented_strategy():
    with pytest.raises(ValueError, match="Unknown retrieval strategy"):
        RAGService(strategy="hybrid_rerank")


def test_hybrid_forwards_filter_and_uses_fixed_pool_even_at_three(tmp_path, monkeypatch):
    manifest = tmp_path / sparse.INDEX_DIR / "manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.touch()
    service = RAGService(tmp_path, strategy="hybrid_rrf")
    service.encoder = SimpleNamespace(tokenizer=SimpleNamespace(encode=lambda _: SimpleNamespace(ids=[1])))
    monkeypatch.setattr(answer, "open_index", lambda _: nullcontext((SimpleNamespace(count=lambda: 65), {})))
    calls = []
    def dense(collection, encoder, query, top_k, category):
        calls.append(("dense", query, top_k, category))
        return [{"chunk_id": "a", "score_type": "cosine_distance", "score": 0.1}]
    monkeypatch.setattr(answer, "search", dense)
    def lexical(query, top_k, category):
        calls.append(("bm25", query, top_k, category))
        return []
    service.sparse_index = SimpleNamespace(search=lexical)
    assert service.retrieve_hits("publickey", 3, "ssh")[0]["bm25_rank"] is None
    assert calls == [("dense", "publickey", 20, "ssh"), ("bm25", "publickey", 20, "ssh")]
    del service.sparse_index
    with pytest.raises(QAError, match="build-sparse"):
        service.retrieve_hits("publickey", 3, "ssh")


def test_dev_scoring_keeps_missing_spans_and_excludes_private_questions():
    positives = [{"answerable": True, "gold_doc_ranks": {"a": 2, "b": None},
                  "evidence_ranks": [{"rank": 3}, {"rank": None}], "in_context": [True, False]}]
    private = {"answerable": False, "gold_doc_ranks": {}, "evidence_ranks": [], "in_context": []}
    assert summarize([*positives, private]) == {
        "answerable": 1, "unanswerable": 1, "macro_doc_recall": 0.5, "doc_mrr": 0.5,
        "spans": 2, "spans_retrieved": 1, "complete_questions": 0, "context_spans": 1, "complete_contexts": 0}
