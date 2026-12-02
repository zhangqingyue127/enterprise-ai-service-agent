"""Score adaptive coverage and stopping decisions on development questions."""

import json
from hashlib import sha256
from time import perf_counter

from enterprise_agent.rag.adaptive import AdaptiveManualSearch
from enterprise_agent.rag.index import ROOT
from enterprise_agent.rag.manual_retrieval import retrieve


def main():
    service = AdaptiveManualSearch()
    labels = (ROOT / "evaluation/m7_dev.jsonl").read_bytes().replace(b"\r\n", b"\n")
    freeze = json.loads((ROOT / "evaluation/m7_inputs.json").read_bytes())
    if sha256(labels).hexdigest() != freeze["sha256_lf"]["evaluation/m7_dev.jsonl"]:
        raise ValueError("Development labels differ from the reviewed snapshot")
    rows = []
    for case in map(json.loads, labels.splitlines()):
        refs = case["required_evidence"]
        if not refs and case["category"] != "ambiguous":
            continue
        fixed = retrieve(case["question"], service.index, service.docs, parent=True)
        start = perf_counter()
        result = service.search(case["question"])
        elapsed = (perf_counter() - start) * 1000
        def coverage(hits):
            return [any(h["doc_id"] == ref["doc_id"] and h["start"] <= ref["start"]
                        and h["end"] >= ref["end"] for h in hits) for ref in refs]
        rows.append({"id": case["query_id"], "fixed": coverage(fixed), "adaptive": coverage(result["passages"]),
                     "search_ms": elapsed, "search_calls": result["search_calls"], "parts": result["parts"],
                     "intervals": [[h["doc_id"], h["start"], h["end"]] for h in result["passages"]]})
    eligible = [r for r in rows if r["fixed"]]
    summary = {k: sum(all(r[k]) for r in eligible) for k in ("fixed", "adaptive")}
    summary.update(eligible=len(eligible), clarification=sum(all(p["status"] == "clarify" for p in r["parts"])
                   for r in rows if not r["fixed"]), calls=sum(r["search_calls"] for r in rows))
    out = ROOT / "runs/m9/dev.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "cases": rows}, indent=2), encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
