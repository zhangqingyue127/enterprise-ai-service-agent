"""Combine two ordered candidate lists while retaining their observable ranks."""

STRATEGIES = ("dense", "bm25", "hybrid_rrf")
CANDIDATES = 20
RRF_CONSTANT = 60


def reciprocal_rank_fusion(dense: list[dict], sparse: list[dict], top_k: int) -> list[dict]:
    combined: dict[str, dict] = {}
    for strategy, source_score, hits in (("dense", "cosine_distance", dense), ("bm25", "bm25_score", sparse)):
        for rank, hit in enumerate(hits, 1):
            cid = hit["chunk_id"]
            row = combined.setdefault(cid, {**hit, "strategy": "hybrid_rrf", "score_type": "rrf",
                                             "dense_rank": None, "bm25_rank": None, "score": 0.0})
            key = strategy + "_rank"
            if row[key] is not None:
                raise ValueError("A retrieval branch returned a duplicate chunk ID.")
            row[key] = rank
            row[source_score] = hit["score"]
            row["score"] += 1 / (RRF_CONSTANT + rank)
    ordered = sorted(combined.values(), key=lambda row: (-row["score"], row["chunk_id"]))
    return [{**row, "rank": rank} for rank, row in enumerate(ordered[:top_k], 1)]
