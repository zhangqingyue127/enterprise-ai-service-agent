"""Compare direct and supplied-translation retrieval on the M13 development set."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from enterprise_agent.rag.bilingual import BilingualSearch, ROOT, STRATEGIES
from enterprise_agent.rag.github_docs import save_bytes


def evaluate(output: Path | None, strategy: str) -> None:
    search = BilingualSearch(strategy=strategy)
    labels = ROOT / "evaluation/m13_dev.json"
    variants = ROOT / "evaluation/m14_translations.json"
    manifest = ROOT / "data/manifests/m13_sources.json"
    cases = json.loads(labels.read_text(encoding="utf-8"))
    translations = json.loads(variants.read_text(encoding="utf-8"))
    if set(translations) != {case["id"] for case in cases}:
        raise ValueError("Translation IDs differ from the reviewed evaluation cases.")
    sources = {
        row["doc_id"]: (ROOT / row["path"]).read_bytes().decode("utf-8")
        for row in json.loads(manifest.read_text(encoding="utf-8"))
    }
    runs = []
    for case in cases:
        doc_id, quote = case["doc_id"], case["quote"]
        if doc_id is not None and sources[doc_id].count(quote) != 1:
            raise ValueError(f"Evidence drift in {case['id']}")
        for translation in (None, translations[case["id"]]):
            result = search.search(case["question"], 3, translation=translation)
            ranked = []
            evidence_rank = None
            for hit in result["passages"]:
                if sources[hit["doc_id"]][hit["start"]:hit["end"]] != hit["text"]:
                    raise ValueError(f"Inexact citation in {case['id']}")
                if evidence_rank is None and hit["doc_id"] == doc_id and quote in hit["text"]:
                    evidence_rank = hit["rank"]
                ranked.append({key: hit[key] for key in ("rank", "doc_id", "start", "end", "score")})
            runs.append({
                "id": case["id"], "query_language": case["query_language"],
                "query_mode": result["query_mode"], "search_text": result["search_text"],
                "answerable": doc_id is not None, "evidence_rank": evidence_rank, "hits": ranked,
            })
    for mode in ("original", "supplied_translation"):
        subset = [r for r in runs if r["query_mode"] == mode and r["answerable"]]
        ranks = Counter(r["evidence_rank"] for r in subset)
        print(f"{mode}: evidence@1 {ranks[1]}/{len(subset)}, "
              f"evidence@3 {len(subset) - ranks[None]}/{len(subset)}")
    print(f"{len(search.chunks)} passages; {len(runs)} ranked lists")
    if output:
        # Hash normalized UTF-8 text to identify inputs across LF and CRLF checkouts.
        hashes = {p.name: sha256(p.read_text(encoding="utf-8").encode()).hexdigest()
                  for p in (manifest, labels, variants)}
        packet = {"input_hashes": hashes, "strategy": strategy, "top_k": 3,
                  "passage_count": len(search.chunks), "runs": runs}
        save_bytes(output, (json.dumps(packet, ensure_ascii=False, indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the full ranked lists and input digests.")
    parser.add_argument("--strategy", choices=STRATEGIES, default="bm25")
    args = parser.parse_args()
    evaluate(args.output, args.strategy)
