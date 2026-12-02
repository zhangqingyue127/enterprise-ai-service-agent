"""Look beyond retrieved chunks in the reviewed local GitHub Docs articles."""

import json
import re
from hashlib import sha256
from pathlib import Path

from enterprise_agent.rag.context import Passage
from enterprise_agent.rag.github_docs import PROCESSED
from enterprise_agent.rag.index import CORPUS_SHA
from enterprise_agent.rag.sparse import BM25Index, tokenize


STOP = frozenset("a an the how what which when where who why is are do does did i we can should "
                 "would could must my our to of for and in on with it this that before after from".split())


class ArticleLookup:
    def __init__(self, root: Path):
        raw = (root / PROCESSED).read_bytes()
        if sha256(raw).hexdigest() != CORPUS_SHA:
            raise ValueError("The article snapshot does not match the reviewed corpus.")
        self.docs = {doc["doc_id"]: doc for doc in map(json.loads, raw.splitlines())}
        anchors = []
        for doc_id, doc in self.docs.items():
            # Rank paragraphs; return neighboring text too so that a code example
            # or condition on the other side of a blank line remains available.
            blocks = list(re.finditer(r"[^\n].*?(?=\n[ \t]*\n|\Z)", doc["content"], re.S))
            for i, block in enumerate(blocks):
                start = max(blocks[max(0, i - 1)].start(), block.start() - 600)
                end = min(blocks[min(len(blocks) - 1, i + 1)].end(), start + 1800)
                anchors.append(dict(chunk_id=f"{doc_id}@{block.start()}", doc_id=doc_id, section="",
                                    text=block[0], start=start, end=end))
        self.index = BM25Index(anchors)

    def expand(self, parts: list[str], initial: list[Passage]) -> list[Passage]:
        passages = list(initial)
        # Preserve rank and source IDs. A top hit can end inside an example,
        # immediately before the sentence that explains how to interpret it.
        remaining = 6000
        for i, passage in enumerate(initial[:2]):
            doc = self.docs.get(passage.doc_id)
            if doc is None:
                raise ValueError("A retrieved article has no reviewed original.")
            body = doc["content"]
            if doc["revision"] != passage.revision or body[passage.start:passage.end] != passage.text:
                raise ValueError("A retrieved passage differs from its reviewed source interval.")
            left = body.find("\n", max(0, passage.start - 600), passage.start)
            start = 0 if passage.start < 600 else (left + 1 if left >= 0 else passage.start)
            right = body.rfind("\n", passage.end, passage.end + 600)
            end = len(body) if len(body) - passage.end < 600 else max(passage.end, right)
            if (start, end) != (passage.start, passage.end):
                passages[i] = passage.model_copy(update=dict(start=start, end=end, text=body[start:end],
                    section=passage.section + " · with adjacent article text"))
                remaining -= passage.start - start + end - passage.end
        ranked = []
        for part in parts:
            terms = " ".join(w for w in tokenize(part) if w not in STOP)
            ranked.append(self.index.search(terms, 8) if terms else [])
        for _ in range(2):
            for candidates in ranked:
                while candidates:
                    hit = candidates.pop(0)
                    doc = self.docs[hit["doc_id"]]
                    start, end = hit["start"], hit["end"]
                    if end - start > remaining or any(p.doc_id == hit["doc_id"] and
                            min(p.end, end) - max(p.start, start) >= .9 * (end - start) for p in passages):
                        continue
                    passages.append(Passage(source_id=f"S{len(passages)+1}", doc_id=hit["doc_id"],
                        revision=doc["revision"], title=doc["title"], section=doc["title"] + " · original article",
                        url=doc["source_url"], start=start, end=end, text=doc["content"][start:end], chunks=[]))
                    remaining -= end - start
                    break
        return passages
