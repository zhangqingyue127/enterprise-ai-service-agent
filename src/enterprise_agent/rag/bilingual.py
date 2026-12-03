"""Lexical retrieval over the reviewed English and Chinese GitHub Docs snapshots."""

import json
import re
from hashlib import sha256
from pathlib import Path

from enterprise_agent.rag.index import validate_query
from enterprise_agent.rag.sparse import BM25Index, tokenize


ROOT = Path(__file__).resolve().parents[3]
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")
WINDOW, OVERLAP = 600, 120
STRATEGIES = ("bm25", "english-dense", "m3", "m3-rerank")


def bilingual_terms(text: str) -> list[str]:
    terms = tokenize(text)
    for run in HAN.findall(text):
        terms.extend(run)
        terms.extend(run[i:i + 2] for i in range(len(run) - 1))
    return terms


def load_passages(root: Path) -> list[dict]:
    rows = json.loads((root / "data/manifests/m13_sources.json").read_text(encoding="utf-8"))
    chunks = []
    for row in rows:
        path = root / row["path"]
        doc_id = row["doc_id"]
        if not re.fullmatch(r"(en|zh)-[a-z0-9-]+", doc_id) or path != root / "data/m13" / f"{doc_id}.md":
            raise ValueError(f"Unexpected M13 document path for {doc_id}.")
        data = path.read_bytes()
        if sha256(data).hexdigest() != row["content_sha256"]:
            raise ValueError(f"Changed M13 document: {doc_id}.")
        body = data.decode("utf-8")
        for start in range(0, len(body), WINDOW - OVERLAP):
            end = min(start + WINDOW, len(body))
            chunks.append({
                "chunk_id": f"{doc_id}:{start}", "doc_id": doc_id, "section": row["title"],
                "language": row["language"], "source_url": row["source_url"],
                "revision": row["revision"], "content_sha256": row["content_sha256"],
                "start": start, "end": end, "text": body[start:end],
            })
            if end == len(body):
                break
    return chunks


class BilingualSearch:
    def __init__(self, root: Path = ROOT, *, strategy: str = "bm25"):
        self.chunks = load_passages(root)
        self.strategy = strategy
        self.reranker = None
        if strategy == "bm25":
            self.index = BM25Index(self.chunks, tokenizer=bilingual_terms)
        elif strategy in STRATEGIES[1:]:
            import numpy as np
            from enterprise_agent.rag.embeddings import BGEEncoder, MODEL_DIR

            from enterprise_agent.rag.m3 import M3Model

            self.encoder = BGEEncoder(root / MODEL_DIR) if strategy == "english-dense" else M3Model(root)
            vectors = self.encoder.embed_documents([c["section"] + "\n" + c["text"] for c in self.chunks])
            self.vectors = np.asarray(vectors, dtype=np.float32)
            if strategy == "m3-rerank":
                self.reranker = M3Model(root, reranker=True)
        else:
            raise ValueError(f"Unknown bilingual search strategy: {strategy}")

    def search(self, question: str, top_k: int = 3, *, translation: str | None = None) -> dict:
        validate_query(question, top_k)
        search_text = question if translation is None else translation
        validate_query(search_text, top_k)
        if self.strategy == "bm25":
            passages = self.index.search(search_text, top_k)
        else:
            import numpy as np

            query_vector = np.asarray(self.encoder.embed_query(search_text), dtype=np.float32)
            scores = self.vectors @ query_vector
            order = sorted(range(len(scores)), key=lambda i: (-scores[i], self.chunks[i]["chunk_id"]))
            score_type = "cosine"
            if self.reranker:
                candidates = order[:max(top_k, 12)]
                texts = [self.chunks[i]["section"] + "\n" + self.chunks[i]["text"] for i in candidates]
                logits = self.reranker.predict(texts, question=question)
                ranked_scores = dict(zip(candidates, logits, strict=True))
                order = sorted(candidates, key=lambda i: (-ranked_scores[i], self.chunks[i]["chunk_id"]))
                scores = ranked_scores
                score_type = "cross_encoder_logit"
            passages = [{**self.chunks[i], "score": float(scores[i]), "rank": rank,
                         "strategy": self.strategy, "score_type": score_type}
                        for rank, i in enumerate(order[:top_k], 1)]
        return {
            "question": question, "search_text": search_text, "strategy": self.strategy,
            "query_mode": "original" if translation is None else "supplied_translation",
            "passages": passages,
        }
