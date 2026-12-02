"""Experimental retrieval over versioned Git release manuals."""

import json
import re
from hashlib import sha256
from pathlib import Path

from enterprise_agent.rag.index import ROOT
from enterprise_agent.rag.chunker import ChunkConfig, split_document
from enterprise_agent.rag.loader import DocumentRecord
from enterprise_agent.rag.sparse import BM25Index


def checked_docs():
    manifest = json.loads((ROOT / "data/manifests/m7_git_manuals.json").read_bytes())
    rows = [json.loads(line) for line in (ROOT / "data/processed/m7_git_manuals.jsonl").read_bytes().splitlines()]
    docs = {d["doc_id"]: d for d in rows}
    if len(docs) != len(rows) or len(rows) != len(manifest["documents"]):
        raise ValueError("Corpus counts differ")
    for ref in manifest["documents"]:
        doc = docs[ref["doc_id"]]
        if (any(ref[key] != value for key, value in doc.items() if key not in {"content", "retrieved_at"})
                or sha256(doc["content"].encode()).hexdigest() != ref["content_sha256"]):
            raise ValueError(f"Changed article: {doc['doc_id']}")
    return docs


def rewrite(question: str) -> str:
    cleaned = re.sub(r"^(?:how (?:do|can) I|which (?:Git )?(?:command|utility|tool))\s+", "", question, flags=re.I)
    synonyms = {r"\bfolder\b": "directory", r"\bsave aside\b": "stash",
                r"\bchange history\b": "commit log", r"\bundo\b": "revert restore",
                r"\bline attribution\b": "blame", r"\bchecksum\b": "hash"}
    return " ".join([cleaned] + [extra for pattern, extra in synonyms.items() if re.search(pattern, cleaned, re.I)])


def manual_index(docs, size=384, overlap=64):
    chunks = [{"chunk_id": c.chunk_id, "doc_id": c.doc_id, "section": " / ".join(c.section_path),
               "text": c.text, "start": c.char_start, "end": c.char_end, "category": c.category}
              for doc in docs.values() for c in split_document(DocumentRecord(**doc), ChunkConfig(size, overlap))]
    return BM25Index(chunks)


class PairRanker:
    def __init__(self, directory: Path):
        from tokenizers import Tokenizer
        import onnxruntime as ort

        files = {"tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
                 "model_quint8_avx2.onnx": "a1ebdfe09dc81382cfabe64ddce946c1e75c9afaef0ec4e8d4f6d8274b23b48c"}
        for name, expected in files.items():
            if sha256((directory / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f"Unexpected TinyBERT artifact: {name}")
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(directory / "model_quint8_avx2.onnx"), opts,
                                            providers=["CPUExecutionProvider"])

    def rank(self, question, hits):
        import numpy as np

        if not hits:
            return []
        pairs = self.tokenizer.encode_batch([(question, h["doc_id"] + " " + h["text"]) for h in hits])
        fields = {"input_ids": "ids", "attention_mask": "attention_mask", "token_type_ids": "type_ids"}
        inputs = {i.name: np.array([getattr(p, fields[i.name]) for p in pairs], dtype=np.int64)
                  for i in self.session.get_inputs()}
        scores = self.session.run(None, inputs)[0].reshape(-1)
        return [h for _, h in sorted(zip(scores, hits, strict=True), key=lambda pair: -pair[0])]


def retrieve(question, index, docs, *, rewritten=False, parent=False, ranker=None):
    hits = index.search(rewrite(question) if rewritten else question, 12)
    if ranker is not None:
        hits = ranker.rank(question, hits)
    result = []
    for hit in hits[:5]:
        body = docs[hit["doc_id"]]["content"]
        start = max(0, hit["start"] - 400) if parent else hit["start"]
        end = min(len(body), hit["end"] + 400 if parent else hit["end"], start + 2000)
        result.append({**hit, "start": start, "end": end, "text": body[start:end]})
    return result
