"""Check development labels and exact source spans against the prepared corpus offline."""

import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

from enterprise_agent.rag.github_docs import PROCESSED


ROOT = Path(__file__).resolve().parents[1]


def check_smoke(root: Path) -> None:
    records = [json.loads(line) for line in (root / PROCESSED).read_text(encoding="utf-8").splitlines()]
    docs = {row["doc_id"]: row for row in records}
    cases = [json.loads(line) for line in (root / "evaluation/dev_smoke.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(docs) != len(records) or len({c["case_id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate document or case ID.")
    counts = Counter()
    for case in cases:
        cid = case["case_id"]
        refs = case["evidence"]
        ids = list(dict.fromkeys(ref["doc_id"] for ref in refs))
        if (case["split"] != "dev" or not case["reviewed"] or not case["query"].strip()
                or case["expected_doc_ids"] != ids or case["is_answerable"] != bool(refs)
                or bool(case["expected_facts"]) != bool(refs) or not case["notes"].strip()
                or not case["reference_answer"].strip()
                or (not refs and not case["reference_answer"].startswith("Pending confirmation."))):
            raise ValueError(f"{cid}: inconsistent review labels.")
        for ref in refs:
            doc = docs[ref["doc_id"]]
            text = doc["content"]
            start, end = ref["char_start"], ref["char_end"]
            if (sha256(text.encode()).hexdigest() != ref["content_sha256"]
                    or not 0 <= start < end <= len(text) or text[start:end] != ref["quote"]):
                raise ValueError(f"{cid}: stale evidence span or content hash.")
        counts["answerable" if refs else "unanswerable"] += 1
        counts["spans"] += len(refs)
    if counts["answerable"] < 5 or counts["unanswerable"] < 2:
        raise ValueError("Insufficient reviewed cases for M1.2.")
    print(f"{counts['answerable']} answerable | {counts['unanswerable']} unanswerable | "
          f"{counts['spans']} exact evidence spans")


if __name__ == "__main__":
    try:
        check_smoke(ROOT)
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"Smoke case check failed: {exc}")
