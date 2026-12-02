"""Paired development ablation using identical query, candidate and context limits."""

import json
from time import perf_counter

from check_m7 import checked_docs, load_rows
from enterprise_agent.rag.index import ROOT
from enterprise_agent.rag.manual_retrieval import PairRanker, manual_index, retrieve


def main():
    docs = checked_docs()
    base, children = manual_index(docs), manual_index(docs, 128, 24)
    ranker = PairRanker(ROOT / "data/models/m8-tinybert")
    dev = [r for r in load_rows(ROOT / "evaluation/m7_dev.jsonl") if r["required_evidence"]]
    settings = {"baseline": (False, False, False), "rewrite": (True, False, False),
                "parent_child": (False, True, False), "rerank": (False, False, True),
                "combined": (True, True, True)}
    rows = []
    for i, case in enumerate(dev):
        names = list(settings)
        for name in names[i % len(names):] + names[:i % len(names)]:
            rw, parent, rr = settings[name]
            started = perf_counter()
            hits = retrieve(case["question"], children if parent else base, docs, rewritten=rw,
                            parent=parent, ranker=ranker if rr else None)
            ms = (perf_counter() - started) * 1000
            facts = [any(h["doc_id"] == e["doc_id"] and h["start"] <= e["start"] and h["end"] >= e["end"]
                         for h in hits) for e in case["required_evidence"]]
            rows.append(dict(case=case["query_id"], strategy=name, elapsed_ms=ms, facts=facts,
                             intervals=[(h["doc_id"], h["start"], h["end"]) for h in hits]))
    output = ROOT / "runs/m8/dev-ablation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for name in settings:
        group = [r for r in rows if r["strategy"] == name]
        print(name, sum(all(r["facts"]) for r in group), "/", len(group),
              "P95 ms", round(sorted(r["elapsed_ms"] for r in group)[-1], 2))


if __name__ == "__main__":
    main()
