"""Bounded, extractive Git manual lookup with observable stopping decisions."""

import re
from functools import cached_property

from enterprise_agent.rag.manual_retrieval import checked_docs, manual_index, rewrite


STOP = set("what which who where when why how can could would should do does did the a an to for by in from on of with at me i my and or its it is as be git command tool utility option use using one file files".split())
PART = re.compile(r"\?\s+(?=\w)|,?\s+and\s+(?=(?:how|what|which|can|make|then)\b)", re.I)
PRIVATE = re.compile(r"\b(?:our (?:team|organi[sz]ation|hosted|internal)|my (?:current|actual)|right now|my last|on my machine)\b", re.I)
VAGUE = re.compile(r"\b(?:a warning|an error|it failed|something went wrong)\b", re.I)
FLAGS = re.compile(r"(?<![\w-])--[\w-]+")


def terms(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOP


def qualifies(part: str, hit: dict) -> bool:
    words = terms(part)
    available = terms(hit["doc_id"] + " " + hit["text"])
    return (bool(words) and len(words & available) / len(words) >= 0.55
            and set(FLAGS.findall(part)) <= set(FLAGS.findall(hit["text"])))


class AdaptiveManualSearch:
    @cached_property
    def docs(self):
        return checked_docs()

    @cached_property
    def index(self):
        return manual_index(self.docs, 128, 24)

    def search(self, question: str) -> dict:
        if not question.strip() or len(question) > 4000:
            raise ValueError("Enter a question of 1 to 4000 characters.")
        parts = [p.strip() for p in PART.split(question.strip()) if p.strip()]
        if not 1 <= len(parts) <= 2:
            raise ValueError("Ask up to two parts per manual lookup.")
        result = {"parts": [], "search_calls": 0, "passages": []}
        for part in parts:
            item = {"question": part, "status": "insufficient", "attempts": [], "sources": []}
            result["parts"].append(item)
            if PRIVATE.search(part) or (VAGUE.search(part) and not FLAGS.search(part) and len(terms(part)) < 12):
                item.update(status="clarify", message="Provide the observed command, output or applicable local policy.")
                continue
            # Reserve capacity for each part so one broad query cannot crowd out another.
            limit = 2 if len(parts) == 2 else 5
            for depth in (3, 12):
                query = part if depth == 3 else rewrite(part)
                hits = self.index.search(query, depth)
                result["search_calls"] += 1
                selected = []
                for hit in hits:
                    body = self.docs[hit["doc_id"]]["content"]
                    left = max(0, hit["start"] - 400)
                    right = min(len(body), hit["end"] + 400, left + 2000)
                    passage = {"doc_id": hit["doc_id"], "start": left, "end": right, "text": body[left:right],
                               "url": self.docs[hit["doc_id"]]["source_url"]}
                    if qualifies(part, passage):
                        selected.append(passage)
                    if len(selected) == limit:
                        break
                item["attempts"].append({"depth": depth, "candidates": len(hits), "accepted": len(selected)})
                if selected:
                    for passage in selected:
                        if passage not in result["passages"]:
                            result["passages"].append(passage)
                        item["sources"].append(result["passages"].index(passage) + 1)
                    item["status"] = "evidence_candidate"
                    break
            if item["status"] == "insufficient":
                item["message"] = "No candidate met the local evidence rule. Supply the exact operation or option."
        return result
