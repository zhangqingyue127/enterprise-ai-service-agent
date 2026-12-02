"""Evaluate the frozen retrieval pair. No provider, tool, or ticket database is used."""

import csv
import json
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from enterprise_agent.rag.answer import RAGService
from enterprise_agent.rag.context import build_context, prompt_context
from enterprise_agent.rag.github_docs import PROCESSED
from enterprise_agent.rag.index import ROOT


FREEZE = Path("evaluation/m5_freeze.json")
TEST = Path("evaluation/m5_retrieval_test.jsonl")


def json_file(path: Path, value: object):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def verify_freeze(root: Path) -> dict:
    manifest = json.loads((root / FREEZE).read_bytes())
    for name, expected in manifest["sha256"].items():
        data = (root / name).read_bytes()
        if name.endswith((".py", ".jsonl", ".json")) and not name.startswith("data/"):
            data = data.replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"Frozen input changed: {name}")
    return manifest


def label_case(case: dict, docs: dict) -> list[list[dict]]:
    labels = []
    for fact in case["facts"]:
        alternatives = []
        for quote in fact["quotes"]:
            matches = []
            for doc in docs.values():
                pos = doc["content"].find(quote)
                while pos >= 0:
                    matches.append(dict(doc_id=doc["doc_id"], start=pos, end=pos+len(quote), quote=quote))
                    pos = doc["content"].find(quote, pos+1)
            if not matches:
                raise ValueError(f"Missing frozen evidence in {case['case_id']}: {quote}")
            alternatives.extend(matches)
        labels.append(alternatives)
    return labels


def covers(item: dict, ref: dict) -> bool:
    return (item["doc_id"] == ref["doc_id"] and item["start"] <= ref["start"] and item["end"] >= ref["end"]
            and item["text"][ref["start"]-item["start"]:ref["end"]-item["start"]] == ref["quote"])


def measure(service, case, labels, docs, config):
    start = perf_counter()
    hits = service.retrieve_hits(case["query"], config["top_k"])
    milliseconds = (perf_counter()-start) * 1000
    def tokens(value):
        return len(service.encoder.offsets(value))
    context = [p.model_dump() for p in build_context(hits, tokens, config["context_budget"])]
    for item in [*hits, *context]:
        doc = docs[item["doc_id"]]
        if doc["revision"] != item["revision"] or doc["content"][item["start"]:item["end"]] != item["text"]:
            raise ValueError("Passage differs from the reviewed source snapshot.")
    ranks = [next((h["rank"] for h in hits if any(covers(h, ref) for ref in refs)), None) for refs in labels]
    in_context = [any(covers(p, ref) for ref in refs for p in context) for refs in labels]
    doc_ranks = {doc: next((h["rank"] for h in hits if h["doc_id"] == doc), None)
                 for doc in sorted({ref["doc_id"] for refs in labels for ref in refs})}
    return dict(hits=hits, context=context, fact_ranks=ranks, in_context=in_context, doc_ranks=doc_ranks,
                retrieval_ms=milliseconds, error=None)


def metrics(rows: list[dict]) -> dict:
    positive = [r for r in rows if r["facts"]]
    complete = sum(r["error"] is None and all(r["in_context"]) for r in positive)
    return dict(cases=len(rows), positive=len(positive), negative=len(rows)-len(positive),
                failures=sum(r["error"] is not None for r in rows), complete=complete,
                found=sum(sum(r["in_context"]) for r in positive), facts=sum(len(r["facts"]) for r in positive),
                macro_doc_recall=sum(sum(rank is not None for rank in r["doc_ranks"].values()) /
                                     len(r["doc_ranks"]) for r in positive if r["doc_ranks"])/len(positive),
                evidence_mrr=sum(1/min(ranks) for r in positive if (ranks:=[i for i in r["fact_ranks"] if i]))/len(positive))


def evaluate(root: Path) -> Path:
    manifest = verify_freeze(root)
    cfg = manifest["retrieval"]
    cases = [json.loads(line) for line in (root / TEST).read_bytes().splitlines()]
    docs = {d["doc_id"]: d for d in map(json.loads, (root / PROCESSED).read_bytes().splitlines())}
    labels = {c["case_id"]: label_case(c, docs) for c in cases}
    services = {name: RAGService(root, strategy=name) for name in cfg["strategies"]}
    now = datetime.now(timezone.utc)
    out = root / "runs/m5_holdout" / now.strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True)
    json_file(out/"config.json", dict(**cfg, run_utc=now.isoformat(), provider_requests=0, repeats=1))
    json_file(out/"dataset_manifest.json", manifest)
    rows = []
    with (out/"raw_results.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for i, case in enumerate(cases):
            for name in (cfg["strategies"] if i % 2 == 0 else reversed(cfg["strategies"])):
                row = dict(**case, strategy=name, references=labels[case["case_id"]])
                try:
                    row.update(measure(services[name], case, row["references"], docs, cfg))
                except Exception as exc:
                    row.update(error=f"{type(exc).__name__}: {exc}", hits=[], context=[], fact_ranks=[None]*len(case["facts"]),
                               in_context=[False]*len(case["facts"]), doc_ranks={}, retrieval_ms=None)
                stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True)+"\n")
                stream.flush()
                rows.append(row)
    scores = {name: metrics([r for r in rows if r["strategy"]==name]) for name in services}
    with (out/"summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["strategy", *next(iter(scores.values()))])
        writer.writeheader()
        for name, values in scores.items():
            writer.writerow(dict(strategy=name, **values))
    report = ["# Frozen retrieval comparison", "", "| Strategy | Complete contexts | Facts in context | Document recall | Evidence MRR | Errors |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, m in scores.items():
        report.append(f"| {name} | {m['complete']}/{m['positive']} | {m['found']}/{m['facts']} | "
                      f"{m['macro_doc_recall']:.3f} | {m['evidence_mrr']:.3f} | {m['failures']} |")
    report += ["", "The first complete reference interval for each fact earns credit. Alternative expressions were "
               "declared before retrieval. Unanswerable cases have no positive evidence labels. Answer accuracy, citation "
               "support and abstention are unmeasured. Recorded elapsed times include first-use startup for each method.",
               "", "## Paired cases", "", "| Case | Question | Dense fact ranks | Hybrid fact ranks |",
               "| --- | --- | --- | --- |"]
    misses = ["# Cases for evidence review", ""]
    for case in cases:
        pair = {r["strategy"]:r for r in rows if r["case_id"] == case["case_id"]}
        ranks = [" / ".join(str(n) if n else "miss" for n in pair[key]["fact_ranks"]) or "unlabeled" for key in services]
        report.append(f"| {case['case_id']} | {case['query']} | {' | '.join(ranks)} |")
        gaps = [key for key,row in pair.items() if row["error"] or not all(row["in_context"])]
        if gaps or not case["facts"]:
            misses.extend([f"## {case['case_id']}", "", case["query"], ""])
            for key, row in pair.items():
                missed = [f["fact"] for f, ok in zip(case["facts"],row["in_context"]) if not ok]
                detail = row["error"] or ("Missing reference evidence: " + " ".join(missed) if missed else
                                         case.get("reference_answer", "All reference facts found."))
                misses.append(f"- {key} — {detail}")
            misses.append("")
    (out/"report.md").write_text("\n".join(report)+"\n", encoding="utf-8")
    (out/"bad_cases.md").write_text("\n".join(misses)+"\n", encoding="utf-8")
    print(json.dumps(scores, indent=2))
    print(out, flush=True)
    if any(m["failures"] for m in scores.values()):
        raise RuntimeError("Retrieval errors recorded in the run directory.")
    return out


if __name__ == "__main__":
    evaluate(ROOT)
