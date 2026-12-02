"""Measure lexical retrieval on the expanded M7 dev corpus, keeping test labels unopened."""

import argparse
import json
from math import ceil
from pathlib import Path
from time import perf_counter

from check_m7 import checked_docs, load_rows
from enterprise_agent.rag.chunker import split_document
from enterprise_agent.rag.index import ROOT
from enterprise_agent.rag.loader import DocumentRecord
from enterprise_agent.rag.sparse import BM25Index


def benchmark() -> dict:
    docs = checked_docs()
    dev = load_rows(ROOT / "evaluation/m7_dev.jsonl")
    build_start = perf_counter()
    chunks = [{"chunk_id": c.chunk_id, "doc_id": c.doc_id, "section": " / ".join(c.section_path),
               "text": c.text, "start": c.char_start, "end": c.char_end, "category": c.category}
              for record in docs.values() for c in split_document(DocumentRecord(**record))]
    index = BM25Index(chunks)
    build_ms = (perf_counter() - build_start) * 1000
    observations = []
    for case in dev:
        refs = case["required_evidence"]
        if not refs:
            continue
        started = perf_counter()
        hits = index.search(case["question"], 5)
        elapsed_ms = (perf_counter() - started) * 1000
        ranks = [next((h["rank"] for h in hits if h["doc_id"] == e["doc_id"]
                       and h["start"] <= e["start"] and h["end"] >= e["end"]), None) for e in refs]
        observations.append({"query_id": case["query_id"], "search_ms": elapsed_ms, "fact_ranks": ranks,
                             "all_facts": all(rank is not None for rank in ranks),
                             "retrieved_ids": [h["chunk_id"] for h in hits]})
    times = sorted(r["search_ms"] for r in observations)
    return {"strategy": "BM25 top 5, 105 Git release manuals only", "documents": len(docs),
            "lexical_chunks": len(chunks), "index_build_ms": build_ms, "split": "development",
            "total_dev_cases": len(dev), "retrieval_cases": len(times),
            "all_registered_spans_found": sum(r["all_facts"] for r in observations),
            "search_p50_ms": times[ceil(0.50 * len(times)) - 1], "search_p95_ms": times[ceil(0.95 * len(times)) - 1],
            "model_calls": 0, "input_tokens": 0, "output_tokens": 0, "provider_cost_usd": 0,
            "answer_accuracy": None, "observations": observations}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = benchmark()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "observations"}, indent=2))
