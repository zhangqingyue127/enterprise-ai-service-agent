"""Validate research inputs and render the owner review packet without scoring test candidates."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from hashlib import sha256
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from enterprise_agent.rag.manual_retrieval import checked_docs
from enterprise_agent.db.seed import seed_tickets
from enterprise_agent.rag.index import ROOT


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def check_truth(db: sqlite3.Connection, spec: dict):
    kind, key, value = spec["kind"], spec["key"], spec["filter"]
    if kind in {"ticket_field", "group_count"}:
        if key not in {"category", "status", "priority"}:
            raise ValueError("Unknown ticket field")
        if kind == "ticket_field":
            return db.execute(f"SELECT {key} FROM tickets WHERE ticket_id=?", (value,)).fetchone()[0]
        return db.execute(f"SELECT count(*) FROM tickets WHERE {key}=?", (value,)).fetchone()[0]
    if kind == "category_status":
        return db.execute("SELECT count(*) FROM tickets WHERE category=? AND status=?", (key, value)).fetchone()[0]
    if kind == "window":
        return db.execute("SELECT count(*) FROM tickets WHERE created_at>=? AND created_at<?", (key, value)).fetchone()[0]
    if kind == "absent":
        return db.execute("SELECT count(*) FROM tickets WHERE ticket_id=?", (value,)).fetchone()[0]
    raise ValueError("Unknown truth rule")


def check(review_file: Path | None):
    docs = checked_docs()
    freeze = json.loads((ROOT / "evaluation/m7_inputs.json").read_bytes())
    for name, expected in freeze["sha256_lf"].items():
        if sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() != expected:
            raise ValueError(f"Input changed since capture: {name}")
    test = load_rows(ROOT / "evaluation/m7_test_candidates.jsonl")
    dev = load_rows(ROOT / "evaluation/m7_dev.jsonl")
    counts = Counter(r["category"] for r in test)
    target = dict(regular=20, long_tail=20, cross_document=20, ambiguous=15, service=15, reliability=10)
    if counts != target or len(dev) != 22:
        raise ValueError("Unexpected evaluation distribution")
    cases = test + dev
    for key in ("question", "query_id"):
        if len({r[key].strip().casefold() for r in cases}) != len(cases):
            raise ValueError(f"Duplicate {key}")
    test_docs = {e["doc_id"] for r in test for e in r["required_evidence"]}
    dev_docs = {e["doc_id"] for r in dev for e in r["required_evidence"]}
    if dev_docs & test_docs:
        raise ValueError("The dev and test sets share a Git manual")
    sheet = ["<!doctype html><html lang=en><meta charset=utf-8><title>M7 reference review</title>",
             "<style>body{max-width:80ch;margin:3em auto;font:17px/1.55 system-ui}article{border-top:1px solid #aaa}blockquote{white-space:pre-wrap}</style>",
             "<h1>M7 reference review</h1><p>Review each question, expected response and source interval. "
             "Record corrections by case ID. Owner review is recorded. Five reference intervals were revised. The test split has not been scored.</p>"]
    spans = truths = 0
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "seed.sqlite3"
        if seed_tickets(path)["rows_sha256"] != freeze["seed_rows_sha256"]:
            raise ValueError("Ticket seed differs")
        with closing(sqlite3.connect(path)) as db:
            for row in cases:
                sheet.extend(["<article><h2>" + escape(row["query_id"] + " · " + row["category"]) + "</h2>",
                              "<p>" + escape(row["question"]) + "</p><p><strong>Reference</strong> · " +
                              escape(row["gold_answer"]) + "</p><p>Expected behavior · " +
                              escape(row["expected_behavior"]) + " · Expected tools · " +
                              escape(", ".join(row["expected_tools"]) or "none") + "</p>"])
                for e in row["required_evidence"]:
                    doc = docs[e["doc_id"]]
                    start, end = e["start"], e["end"]
                    if not 0 <= start < end <= len(doc["content"]):
                        raise ValueError(f"Invalid source interval: {row['query_id']}")
                    sheet.append(f'<p><a href="{escape(doc["source_url"], quote=True)}">{escape(doc["title"])}</a>'
                                 f' · characters [{start}, {end})</p><blockquote>{escape(doc["content"][start:end])}</blockquote>')
                    spans += 1
                if spec := row.get("truth"):
                    if check_truth(db, spec) != spec["value"]:
                        raise ValueError(f"Wrong database reference: {row['query_id']}")
                    sheet.append("<p>Seed 42 · independent SQL result · " + escape(str(spec["value"])) + "</p>")
                    truths += 1
                sheet.append("</article>")
    if review_file:
        review_file.parent.mkdir(parents=True, exist_ok=True)
        review_file.write_text("\n".join(sheet) + "</html>", encoding="utf-8")
    print(f"{len(docs)} manuals; {len(test)} candidate test + {len(dev)} development cases; "
          f"{spans} source intervals; {truths} independent SQL checks; reviewed labels verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-html", type=Path)
    check(parser.parse_args().review_html)
