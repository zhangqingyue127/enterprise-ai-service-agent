"""Score held-out questions and controlled visual cases. Persist raw ranked results."""

import argparse
import hashlib
import io
import json
import time
from pathlib import Path

from enterprise_agent.rag.bilingual import BilingualSearch, ROOT, STRATEGIES
from enterprise_agent.rag.github_docs import save_bytes
from enterprise_agent.rag.media import parse_pdf, render_page, screenshot_search, search_regions
from enterprise_agent.rag.page_search import PageSearch


def measure(function, **kwargs):
    started = time.perf_counter()
    value = function(**kwargs)
    return value, round(1000 * (time.perf_counter() - started), 2)


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(group: str, strategy: str, output: Path) -> None:
    frozen = ROOT / "evaluation/m18_cases.json"
    digest = hashlib.sha256(frozen.read_text(encoding="utf-8").encode()).hexdigest()
    if digest != "dc1ce696985e5618b1cbd0c0867f56b2617fb1f2862f7d526db5981f786d054e":
        raise ValueError("M18 labels changed since review.")
    labels = json.loads(frozen.read_text(encoding="utf-8"))
    folder = ROOT / "data/media"
    for row in json.loads((ROOT / "data/manifests/v3_media.json").read_text(encoding="utf-8")):
        if file_digest(ROOT / row["path"]) != row["sha256"]:
            raise ValueError(f"Media input drift: {row['path']}")
    packet = {"group": group, "strategy": strategy, "label_sha256": digest,
              "provider_requests": 0, "billed_cost": None, "runs": []}
    runs = packet["runs"]
    if group in {"retrieval", "screenshot"}:
        service, packet["setup_ms"] = measure(BilingualSearch, strategy=strategy)
        if group == "retrieval":
            for case in labels["retrieval"]:
                hits, ms = measure(service.search, question=case["question"])
                record_evidence(runs, case, hits["passages"], ms)
        else:
            case = labels["screenshot"]
            result, ms = measure(screenshot_search, data=(folder / case["file"]).read_bytes(),
                                 question="", service=service)
            record_evidence(runs, case, result.pop("passages"), ms)
            packet["observation"] = result
    elif group == "pdf":
        for method in ("plain", "structure"):
            parsed = {}
            for case in labels["media"]:
                name = case["file"]
                if name not in parsed:
                    parsed[name] = measure(parse_pdf, data=(folder / name).read_bytes(), method=method)
                doc, parse_ms = parsed[name]
                hits, ms = measure(search_regions, document=doc, question=case["question"])
                def supports(hit):
                    return (hit["page"] == case["page"] and all(t in hit["text"] for t in case["required"])
                            and all(t not in hit["text"] for t in case["excludes"]))
                runs.append({"id": case["id"], "method": method, "file": name, "parse_ms": parse_ms,
                             "search_ms": ms, "hit_rank": next((h["rank"] for h in hits if supports(h)), None),
                             "hits": hits})
    else:
        paths = sorted(folder.glob("*.pdf"))
        index, packet["setup_ms"] = measure(PageSearch, paths=paths)
        for case in labels["page_crops"]:
            page = render_page((folder / case["file"]).read_bytes(), case["page"], 850)
            x0, y0, x1, y1 = case["box"]
            crop = page.crop((x0*page.width, y0*page.height, x1*page.width, y1*page.height))
            buffer = io.BytesIO()
            crop.save(buffer, format="PNG")
            for mode in ("text", "crop", "fusion"):
                hits, ms = measure(index.search, question="" if mode == "crop" else case["question"],
                                   image=None if mode == "text" else buffer.getvalue())
                rank = next((i for i,h in enumerate(hits,1) if h["file"] == case["file"]
                             and h["page"] == case["page"]), None)
                runs.append({"id": case["id"], "method": mode, "ms": ms, "hit_rank": rank, "hits": hits})
    packet["media_hashes"] = {p.name: file_digest(p) for p in sorted(folder.iterdir()) if p.suffix in {".pdf",".png"}}
    save_bytes(output, (json.dumps(packet, indent=2, ensure_ascii=False) + "\n").encode())
    for run in runs:
        print(run["id"], run.get("method", strategy), run["hit_rank"])


def record_evidence(runs: list, case: dict, hits: list, ms: float):
    body = (ROOT / "data/m13" / f"{case['doc_id']}.md").read_bytes().decode()
    if case["quote"] not in body:
        raise ValueError("Registered quote missing from its source.")
    for hit in hits:
        article = (ROOT / "data/m13" / f"{hit['doc_id']}.md").read_bytes().decode()
        if article[hit["start"]:hit["end"]] != hit["text"]:
            raise ValueError("Returned citation drifted.")
    rank = next((hit["rank"] for hit in hits if hit["doc_id"] == case["doc_id"] and case["quote"] in hit["text"]), None)
    runs.append({"id": case.get("id","S1"), "ms": ms, "hit_rank": rank, "hits": hits})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=["retrieval","pdf","screenshot","pages"])
    parser.add_argument("--strategy", choices=STRATEGIES, default="bm25")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evaluate(args.group, args.strategy, args.output)
