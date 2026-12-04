"""Bounded worker entry point for extracting text from a departmental PDF."""

import sys

from enterprise_agent.rag.media import parse_pdf


def main():
    raw = sys.stdin.buffer.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("PDF exceeds the department import limit.")
    pages = parse_pdf(raw)["pages"]
    text = "\n\n".join(f"Page {page['page']}\n" + "\n".join(r["text"] for r in page["regions"])
                         for page in pages if page["regions"]).strip()
    if not 1 <= len(text) <= 64000:
        raise ValueError("Extracted text must contain 1 to 64,000 characters.")
    sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
