"""Verify the bilingual development packet offline, including exact evidence spans."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    rows = json.loads((ROOT / "data/manifests/m13_sources.json").read_text(encoding="utf-8"))
    cases = json.loads((ROOT / "evaluation/m13_dev.json").read_text(encoding="utf-8"))
    if Counter(row["language"] for row in rows) != {"en": 3, "zh": 3}:
        raise ValueError("Expected three documents per language.")
    for field in ("doc_id", "source_url", "path", "raw_sha256", "content_sha256"):
        if len({row[field] for row in rows}) != len(rows):
            raise ValueError(f"Duplicate {field}.")

    documents = {}
    raw_count = 0
    for row in rows:
        doc_id = row["doc_id"]
        language = row["language"]
        path = ROOT / row["path"]
        if path != ROOT / "data/m13" / f"{doc_id}.md" or not all(row.values()):
            raise ValueError(f"Invalid manifest entry for {doc_id}.")
        data = path.read_bytes()
        if sha256(data).hexdigest() != row["content_sha256"]:
            raise ValueError(f"Changed document: {doc_id}")
        body = data.decode("utf-8")
        if (not body.startswith(f"# {row['title']}\n")
                or not row["source_url"].startswith(f"https://docs.github.com/{language}/")
                or row["revision"] != f"sha256:{row['raw_sha256']}"
                or row["license"] != "CC-BY-4.0" or "{{" in body or "{%" in body):
            raise ValueError(f"Invalid source metadata or template in {doc_id}.")
        raw = ROOT / row["raw_path"]
        if raw.exists():
            if sha256(raw.read_bytes()).hexdigest() != row["raw_sha256"]:
                raise ValueError(f"Changed raw snapshot: {doc_id}")
            raw_count += 1
        documents[doc_id] = (language, body)

    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate case ID.")
    coverage = Counter()
    negatives = Counter()
    for case in cases:
        case_id, language = case["id"], case["query_language"]
        if language not in {"en", "zh"} or not case["question"] or not case["expected_answer"]:
            raise ValueError(f"Missing question, answer or language in {case_id}.")
        doc_id, quote = case["doc_id"], case["quote"]
        if doc_id is None:
            if quote is not None:
                raise ValueError(f"Unexpected evidence on {case_id}.")
            negatives[language] += 1
            print(f"{case_id} {language}: abstain")
            continue
        source_language, body = documents[doc_id]
        if language == source_language or not quote or body.count(quote) != 1:
            raise ValueError(f"Invalid cross-language evidence for {case_id}.")
        start = body.index(quote)
        print(f"{case_id} {language} -> {doc_id} [{start}, {start + len(quote)})")
        coverage[doc_id] += 1
    if coverage != Counter(documents.keys()) or negatives != {"en": 1, "zh": 1}:
        raise ValueError("Incomplete evidence coverage or abstention cases.")
    print(f"{len(rows)} documents, {raw_count} original snapshots present, {len(cases)} development cases")


if __name__ == "__main__":
    main()
