"""Compare four local policies on reviewed data and keep per-query receipts."""

import argparse
import json
from hashlib import sha256
from math import ceil
from time import perf_counter

from enterprise_agent.rag.efficient import ManualService
from enterprise_agent.rag.embeddings import BGEEncoder, MODEL_DIR
from enterprise_agent.rag.index import ROOT
from enterprise_agent.rag.manual_retrieval import PairRanker


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    split = parser.parse_args().split
    file = "evaluation/m7_" + ("test_candidates" if split == "test" else "dev") + ".jsonl"
    raw = (ROOT / file).read_bytes().replace(b"\r\n", b"\n")
    freeze = json.loads((ROOT / "evaluation/m7_inputs.json").read_bytes())
    if sha256(raw).hexdigest() != freeze["sha256_lf"][file]:
        raise ValueError("Reviewed label digest mismatch")
    cases = [r for r in map(json.loads, raw.splitlines()) if r["required_evidence"]]
    enc = BGEEncoder(ROOT / MODEL_DIR)
    rr = PairRanker(ROOT / "data/models/m8-tinybert")
    rows = []
    policies = ("fixed", "compact", "quality_first", "adaptive_model", "repeat")
    for policy in policies:
        service = ManualService(encoder=enc, ranker=rr if policy in {"quality_first", "adaptive_model"} else None,
                                always_rank=policy == "quality_first")
        for case in cases:
            q = case["question"]
            if policy == "repeat":
                service.search(q, compact=False)
            start = perf_counter()
            res = service.search(q, compact=policy == "compact")
            ms = 1000 * (perf_counter() - start)
            hits = res["passages"]
            ok = all(any(h["doc_id"] == e["doc_id"] and h["start"] <= e["start"] and h["end"] >= e["end"]
                         for h in hits) for e in case["required_evidence"])
            rows.append(dict(case=case["query_id"], policy=policy, route=res["route"], cache=res["cache"],
                             complete=ok, ms=ms, context_wordpieces=sum(len(enc.offsets(h["text"])) for h in hits)))
    # Independent public repeat probe. The held-out questions are never edited.
    q = "explain git status --short"
    service.search(q)
    probe = [service.search(prefix + q)["cache"] for prefix in ("Please ", "please ")]
    summary = {}
    for policy in policies:
        group = [r for r in rows if r["policy"] == policy]
        n = len(group)
        summary[policy] = dict(complete=sum(r["complete"] for r in group), n=n,
                               mean_context_wordpieces=round(sum(r["context_wordpieces"] for r in group)/n, 1),
                               p95_ms=round(sorted(r["ms"] for r in group)[ceil(.95*n)-1], 2))
    receipt = {"summary": summary, "courtesy_cache_probe": probe, "provider_calls": 0, "rows": rows}
    dest = ROOT / f"runs/m10/{split}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(summary, probe)


if __name__ == "__main__":
    main()
