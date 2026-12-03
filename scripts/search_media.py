"""Query a PDF, a diagnostic screenshot, or the four-page reference library offline."""

import argparse
import json
from pathlib import Path

from enterprise_agent.rag.bilingual import BilingualSearch, ROOT, STRATEGIES
from enterprise_agent.rag.media import MAX_BYTES, parse_pdf, screenshot_search, search_regions
from enterprise_agent.rag.page_search import PageSearch


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["pdf", "screenshot", "pages"])
    parser.add_argument("--file", type=Path)
    parser.add_argument("--question", default="")
    parser.add_argument("--strategy", choices=STRATEGIES, default="bm25")
    parser.add_argument("--vision", action="store_true", help="Also use the prepared local Gemma 3 model.")
    args = parser.parse_args()
    if args.file and args.file.stat().st_size > MAX_BYTES:
        parser.error("File exceeds 10 MiB.")
    data = args.file.read_bytes() if args.file else b""
    vision = None
    if args.vision:
        from enterprise_agent.rag.local_vision import LocalVision
        vision = LocalVision()
    if args.mode == "pdf":
        result = search_regions(parse_pdf(data), args.question)
    elif args.mode == "screenshot":
        result = screenshot_search(data, args.question, BilingualSearch(strategy=args.strategy), vision=vision)
    else:
        index = PageSearch(sorted((ROOT / "data/media").glob("*.pdf")), vision=vision)
        result = index.search(question=args.question, image=data or None)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
