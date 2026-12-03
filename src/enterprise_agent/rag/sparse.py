"""Local BM25 over the exact passages in the reviewed dense index."""

import json
import math
import re
from collections.abc import Callable
from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from enterprise_agent.rag.github_docs import PROCESSED, save_bytes
from enterprise_agent.rag.index import CONFIG, CORPUS_SHA, INDEX_DIR, SPLITTER, fingerprint, open_index, validate_query


SPARSE_FILE = Path("data/indexes/bm25/index.json")
TOKENIZER_VERSION = "english-technical-v1"
K1, B = 1.2, 0.75
# Keep compounds whole and index their word components for both exact and partial queries.
TOKEN = re.compile(r"(?:(?:[a-z]:[\\/]|~[\\/]|\.{1,2}[\\/]|[\\/])\.?|--?|\.)?\w+(?:[./\\@:+-]+\w+)*", re.ASCII)


def tokenize(text: str) -> list[str]:
    tokens = []
    for word in TOKEN.findall(text.casefold()):
        tokens.append(word)
        parts = re.findall(r"[a-z0-9_]+", word)
        if parts != [word]:
            tokens.extend(parts)
    return tokens


class BM25Index:
    def __init__(self, chunks: list[dict], *, tokenizer: Callable[[str], list[str]] = tokenize):
        if not chunks:
            raise ValueError("The BM25 index contains no passages.")
        self.chunks = chunks
        self.tokenizer = tokenizer
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        lengths = []
        for pos, chunk in enumerate(chunks):
            words = self.tokenizer(chunk["section"] + "\n" + chunk["text"])
            lengths.append(len(words))
            for word, freq in Counter(words).items():
                self.postings[word].append((pos, freq))
        average = sum(lengths) / len(chunks)
        if not average:
            raise ValueError("The BM25 index contains no lexical terms.")
        self.norm = [K1 * (1 - B + B * length / average) for length in lengths]

    def search(self, question: str, top_k: int, category: str | None = None) -> list[dict]:
        validate_query(question, top_k)
        scores: dict[int, float] = defaultdict(float)
        for term in sorted(set(self.tokenizer(question))):
            postings = self.postings.get(term, ())
            if not postings:
                continue
            df = len(postings)
            idf = math.log1p((len(self.chunks) - df + 0.5) / (df + 0.5))
            for pos, freq in postings:
                if category is None or category == self.chunks[pos]["category"]:
                    scores[pos] += idf * freq * (K1 + 1) / (freq + self.norm[pos])
        order = sorted(scores, key=lambda pos: (-scores[pos], self.chunks[pos]["chunk_id"]))
        return [{**self.chunks[pos], "rank": rank, "strategy": "bm25", "score_type": "bm25",
                 "score": scores[pos], "bm25_score": scores[pos]} for rank, pos in enumerate(order[:top_k], 1)]


def sparse_profile(dense: dict) -> dict:
    return {"tokenizer": TOKENIZER_VERSION, "k1": K1, "b": B, "dense_manifest_sha256": fingerprint(dense)}


def load_sparse(root: Path) -> BM25Index:
    path = root / SPARSE_FILE
    if not path.is_file():
        raise ValueError("The BM25 index is missing. Run build-sparse.")
    dense = json.loads((root / INDEX_DIR / "manifest.json").read_text(encoding="utf-8"))
    stored = json.loads(path.read_text(encoding="utf-8"))
    profile = dense["profile"]
    if (stored["profile"] != sparse_profile(dense) or profile["corpus_sha256"] != CORPUS_SHA
            or sha256((root / PROCESSED).read_bytes()).hexdigest() != CORPUS_SHA
            or profile["splitter"] != SPLITTER or profile["chunk_config"] != asdict(CONFIG)):
        raise ValueError("BM25 profile mismatch. Verify the frozen corpus, tokenizer and dense manifest.")
    chunks = stored["chunks"]
    if (len(chunks) != dense["chunk_count"] or fingerprint(chunks) != stored["chunks_sha256"]
            or fingerprint(sorted(c["chunk_id"] for c in chunks)) != dense["chunk_ids_hash"]):
        raise ValueError("BM25 passage data does not match the recorded index.")
    return BM25Index(chunks)


def build_sparse(root: Path) -> BM25Index:
    path = root / SPARSE_FILE
    with open_index(root) as (collection, dense):
        if not path.exists():
            rows = collection.get(include=["documents", "metadatas"])
            chunks = sorted(({"chunk_id": cid, **meta, "text": body} for cid, meta, body in zip(
                rows["ids"], rows["metadatas"], rows["documents"], strict=True)), key=lambda c: c["chunk_id"])
            sources = {doc["doc_id"]: doc for doc in map(json.loads, (root / PROCESSED).read_text(
                encoding="utf-8").splitlines())}
            for chunk in chunks:
                doc = sources[chunk["doc_id"]]
                if (chunk["revision"] != doc["revision"] or chunk["text"] != doc["content"][chunk["start"]:chunk["end"]]):
                    raise ValueError("Dense passage differs from its frozen source.")
            payload = {"profile": sparse_profile(dense), "chunks_sha256": fingerprint(chunks), "chunks": chunks}
            save_bytes(path, json.dumps(payload, sort_keys=True, ensure_ascii=False).encode())
    return load_sparse(root)
