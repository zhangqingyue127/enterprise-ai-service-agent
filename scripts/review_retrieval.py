"""Run the reviewed dev questions against the frozen index and retain every ranked result."""

import json
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from enterprise_agent.rag.embeddings import BGEEncoder, MODEL_DIR
from enterprise_agent.rag.github_docs import save_bytes
from enterprise_agent.rag.index import ROOT, open_index, search


# Preserve the published M1.3 raw file format as runtime search gains new fields.
M13_HIT_FIELDS = ("category", "chunk_id", "cosine_distance", "doc_id", "end", "ordinal",
                  "rank", "revision", "section", "start", "text", "title", "url")


def score(hits: list[dict], case: dict) -> dict:
    doc_ranks = {doc: next((h["rank"] for h in hits if h["doc_id"] == doc), None)
                 for doc in case["expected_doc_ids"]}
    spans = []
    for ref in case["evidence"]:
        rank = next((h["rank"] for h in hits if h["doc_id"] == ref["doc_id"]
                     and h["start"] <= ref["char_start"] and h["end"] >= ref["char_end"]), None)
        spans.append({"doc_id": ref["doc_id"], "quote": ref["quote"], "rank": rank})
    return {"gold_doc_ranks": doc_ranks, "evidence_ranks": spans}


def run(root: Path) -> None:
    cases_file = root / "evaluation/dev_smoke.jsonl"
    cases = [json.loads(line) for line in cases_file.read_text(encoding="utf-8").splitlines()]
    encoder = BGEEncoder(root / MODEL_DIR)
    rows = []
    with open_index(root) as (collection, manifest):
        for case in cases:
            # Only the question is passed to the retriever. Score the returned list afterward.
            hits = [{field: hit[field] for field in M13_HIT_FIELDS}
                    for hit in search(collection, encoder, case["query"])]
            rows.append({"case_id": case["case_id"], "question": case["query"], "hits": hits,
                         "answerable": case["is_answerable"], **score(hits, case)})
    positives = [r for r in rows if r["answerable"]]
    ranks = [[v for v in r["gold_doc_ranks"].values() if v] for r in positives]
    spans = [e["rank"] for r in positives for e in r["evidence_ranks"]]
    totals = {
        "answerable_cases": len(positives), "unanswerable_cases": len(rows) - len(positives),
        "any_gold_doc_hit_at_5": sum(bool(rank) for rank in ranks),
        "all_gold_docs_hit_at_5": sum(len(rank) == len(r["gold_doc_ranks"]) for rank, r in zip(ranks, positives)),
        "macro_doc_recall_at_5": sum(len(rank) / len(r["gold_doc_ranks"]) for rank,r in zip(ranks, positives)) / len(positives),
        "mrr_at_5": sum(1/min(rank) if rank else 0 for rank in ranks) / len(positives),
        "source_spans_found_at_5": sum(rank is not None for rank in spans), "source_spans": len(spans),
        "all_spans_found_cases_at_5": sum(all(e["rank"] for e in r["evidence_ranks"]) for r in positives),
    }
    output = root / "runs/m1_3_dense"
    # Chroma metadata arrives in arbitrary key order. Preserve ranked list order in a stable file.
    results = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode()
    summary = {"run_utc": datetime.now(timezone.utc).isoformat(), "case_sha256": sha256(cases_file.read_bytes()).hexdigest(),
               "raw_results_sha256": sha256(results).hexdigest(), "index_manifest": manifest, "top_k": 5,
               "metrics": totals}
    save_bytes(output / "raw_results.jsonl", results)
    save_bytes(output / "summary.json", json.dumps(summary, indent=2).encode())
    print(json.dumps(totals, indent=2))
    for r in rows:
        print(r["case_id"], r["gold_doc_ranks"], [e["rank"] for e in r["evidence_ranks"]],
              "top:", [h["doc_id"].removeprefix("ghdocs-") for h in r["hits"]])


if __name__ == "__main__":
    run(ROOT)
