"""Run local screenshot generation and text-to-page retrieval on registered M18 cases."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from enterprise_agent.rag.bilingual import BilingualSearch, ROOT
from enterprise_agent.rag.github_docs import save_bytes
from enterprise_agent.rag.local_vision import LocalVision
from enterprise_agent.rag.media import screenshot_search
from enterprise_agent.rag.page_search import PageSearch
from evaluate_v3 import measure, record_evidence


def run(mode: str, output: Path) -> None:
    import hashlib
    frozen = (ROOT / "evaluation/m18_cases.json").read_text(encoding="utf-8")
    digest = hashlib.sha256(frozen.encode()).hexdigest()
    if digest != "dc1ce696985e5618b1cbd0c0867f56b2617fb1f2862f7d526db5981f786d054e":
        raise ValueError("M18 labels changed.")
    cases = json.loads(frozen)
    folder = ROOT / "data/media"
    vision, setup = measure(LocalVision)
    report = {"model":"local Gemma 3 4B", "revision":vision.revision,"setup_ms":setup, "complete":False,
              "provider_requests":0,"billed_cost":None,"label_sha256":digest,"runs":[]}
    def checkpoint():
        save_bytes(output,(json.dumps(report,indent=2,ensure_ascii=False)+"\n").encode())

    print(f"Loaded local vision model in {setup / 1000:.1f}s", flush=True)
    if mode == "screenshot":
        case = cases["screenshot"]
        observation, elapsed = measure(screenshot_search, data=(folder / case["file"]).read_bytes(),
                                      question="", service=BilingualSearch(), vision=vision)
        hits = observation.pop("passages")
        record_evidence(report["runs"],case,hits,elapsed)
        report["observation"] = observation
        checkpoint()
        report["reply"], report["reply_ms"] = measure(vision.answer,
            question="Explain this Git error and give one documented remedy: " + observation["search_text"],
            hits=hits, language="English")
    else:
        index, report["index_setup_ms"] = measure(PageSearch, paths=sorted(folder.glob("*.pdf")), vision=vision)
        print(f"Verified {len(index.page_vectors)} projected pages", flush=True)
        for case in cases["page_crops"]:
            # Each query sees the page images, without its crop, filename or expected page.
            start = perf_counter()
            hits = index.search(question=case["question"],top_k=4)
            elapsed = round((perf_counter()-start)*1000,2)
            for mode_name, sorted_hits in (("native_image",sorted(hits,key=lambda h:h["page_image_rank"])),
                                           ("text_image_fusion",hits)):
                rank = next(i for i,h in enumerate(sorted_hits,1) if (h["file"],h["page"]) == (case["file"],case["page"]))
                report["runs"].append({"id":case["id"],"method":mode_name,"hit_rank":rank,
                                       "shared_scoring_ms":elapsed,"hits":sorted_hits})
            print(case["id"], "completed", flush=True)
            checkpoint()
    report["complete"] = True
    checkpoint()
    print([(r["id"],r["hit_rank"]) for r in report["runs"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["screenshot","pages"])
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    run(args.mode,args.output)
