"""Compare actual local retrievers on the reviewed M1 development questions."""

import json
import math
import platform
import subprocess
import sys
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from enterprise_agent.rag.answer import RAGService
from enterprise_agent.rag.context import build_context, prompt_context
from enterprise_agent.rag.embeddings import BGEEncoder, MODEL_DIR
from enterprise_agent.rag.fusion import CANDIDATES, RRF_CONSTANT, STRATEGIES
from enterprise_agent.rag.github_docs import PROCESSED, save_bytes
from enterprise_agent.rag.index import INDEX_DIR, ROOT
from enterprise_agent.rag.sparse import SPARSE_FILE
from scripts.review_retrieval import score


REPEATS = 3
BUDGET = 3000


def summarize(rows: list[dict]) -> dict:
    positives = [row for row in rows if row["answerable"]]
    docs = [row["gold_doc_ranks"] for row in positives]
    found = [[rank for rank in ranks.values() if rank is not None] for ranks in docs]
    spans = [entry for row in positives for entry in row["evidence_ranks"]]
    return {
        "answerable": len(positives), "unanswerable": len(rows) - len(positives),
        "macro_doc_recall": sum(len(hit) / len(doc) for hit, doc in zip(found, docs)) / len(docs),
        "doc_mrr": sum(1 / min(hit) if hit else 0 for hit in found) / len(docs),
        "spans": len(spans), "spans_retrieved": sum(s["rank"] is not None for s in spans),
        "complete_questions": sum(all(s["rank"] is not None for s in row["evidence_ranks"]) for row in positives),
        "context_spans": sum(sum(row["in_context"]) for row in positives),
        "complete_contexts": sum(all(row["in_context"]) for row in positives),
    }


def distribution(samples: list[float]) -> dict:
    ordered = sorted(samples)
    return {f"p{p}_ms": ordered[math.ceil(p * len(ordered) / 100) - 1] for p in (50, 95)}


def compare(root: Path) -> Path:
    casefile = root / "evaluation/dev_smoke.jsonl"
    cases = [json.loads(line) for line in casefile.read_text(encoding="utf-8").splitlines()]
    sources = {d["doc_id"]: d["content"] for d in map(json.loads, (root / PROCESSED).read_text(
        encoding="utf-8").splitlines())}
    for case in cases:
        for ref in case["evidence"]:
            if sources[ref["doc_id"]][ref["char_start"]:ref["char_end"]] != ref["quote"]:
                raise ValueError(f"Stale reference quote in {case['case_id']}.")

    dense = json.loads((root / INDEX_DIR / "manifest.json").read_text(encoding="utf-8"))
    sparse = json.loads((root / SPARSE_FILE).read_text(encoding="utf-8"))
    cpuinfo = Path("/proc/cpuinfo")
    device = next((line.partition(":")[2].strip() for line in cpuinfo.read_text().splitlines()
                   if line.startswith("model name")), platform.processor()) if cpuinfo.exists() else platform.processor()
    summary = {"run_utc": datetime.now(timezone.utc).isoformat(), "case_sha256": sha256(casefile.read_bytes()).hexdigest(),
               "dense_manifest": dense, "sparse_profile": sparse["profile"], "chunks_sha256": sparse["chunks_sha256"],
               "candidate_depth_per_hybrid_branch": CANDIDATES, "rrf_constant": RRF_CONSTANT, "context_budget": BUDGET,
               "device": device, "platform": platform.platform(), "python": platform.python_version(),
               "provider_requests": 0, "repeats": REPEATS, "metrics": {}, "latency": {}}
    rows = []
    # Count the serialized evidence in the same WordPiece units for every strategy.
    counter = BGEEncoder(root / MODEL_DIR)
    def count_tokens(text: str) -> int:
        return len(counter.offsets(text))

    for strategy in STRATEGIES:
        print(f"Measuring {strategy} ...", flush=True)
        cold = []
        for _ in range(REPEATS):
            start = perf_counter()
            completed = subprocess.run([sys.executable, "-m", "enterprise_agent.cli", "search", "--strategy", strategy,
                                        "--question", cases[0]["query"]], cwd=root, capture_output=True, text=True,
                                       check=True, timeout=120)
            cold.append((perf_counter() - start) * 1000)
            if not json.loads(completed.stdout):
                raise ValueError("Empty reference query during cold timing.")
        service = RAGService(root, strategy=strategy)
        service.retrieve_hits(cases[0]["query"], 5)
        samples = []
        signatures = {}
        for rep in range(REPEATS):
            for case in cases[rep:] + cases[:rep]:
                start = perf_counter()
                hits = service.retrieve_hits(case["query"], 5)
                samples.append({"case_id": case["case_id"], "repeat": rep + 1,
                                "ms": (perf_counter() - start) * 1000})
                ids = [h["chunk_id"] for h in hits]
                if rep:
                    if ids != signatures[case["case_id"]]:
                        raise ValueError(f"Unstable top five: {strategy} {case['case_id']}")
                    continue
                signatures[case["case_id"]] = ids
                # RRF always uses the same 20+20 pool. Only the final cut changes.
                for k in ((5, 3) if strategy == "hybrid_rrf" else (5,)):
                    ranked = hits[:k]
                    context = build_context(ranked, count_tokens, BUDGET)
                    in_context = [any(p.doc_id == r["doc_id"] and p.start <= r["char_start"]
                                      and p.end >= r["char_end"] and p.text[r["char_start"]-p.start:r["char_end"]-p.start] == r["quote"]
                                      for p in context) for r in case["evidence"]]
                    rows.append({"strategy": strategy, "top_k": k, "case_id": case["case_id"], "query": case["query"],
                                 "answerable": case["is_answerable"], "hits": ranked, **score(ranked, case),
                                 "in_context": in_context, "context_tokens": count_tokens(prompt_context(context)),
                                 "context_chunk_ids": [c.chunk_id for p in context for c in p.chunks]})
        summary["latency"][strategy] = {"cold_cli_ms": cold, "warm_retrieve": samples,
                                        **distribution([s["ms"] for s in samples])}
    for strategy, k in dict.fromkeys((r["strategy"], r["top_k"]) for r in rows):
        summary["metrics"][f"{strategy}@{k}"] = summarize(
            [r for r in rows if (r["strategy"], r["top_k"]) == (strategy, k)])
    raw = "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows).encode()
    summary["raw_sha256"] = sha256(raw).hexdigest()
    output = root / "runs/m4_retrieval" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    save_bytes(output / "raw_results.jsonl", raw)
    save_bytes(output / "summary.json", json.dumps(summary, indent=2).encode())
    print(json.dumps(summary["metrics"], indent=2))
    return output


if __name__ == "__main__":
    print(compare(ROOT))
