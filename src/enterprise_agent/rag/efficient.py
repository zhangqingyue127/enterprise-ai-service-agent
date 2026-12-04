"""Process-local, bounded caches for public manual excerpts."""

from copy import copy
import re
from collections import OrderedDict
from threading import RLock

from enterprise_agent.rag.adaptive import terms
from enterprise_agent.rag.manual_retrieval import checked_docs, manual_index, retrieve


def compress(question, hit):
    """Select a contiguous line neighborhood and preserve its original offsets."""
    lines = hit["text"].splitlines(keepends=True)
    if len(lines) < 4:
        return hit
    words = terms(question)
    best = max(range(len(lines)), key=lambda i: len(terms(lines[i]) & words))
    left = sum(map(len, lines[:max(0, best - 1)]))
    text = "".join(lines[max(0, best - 1):best + 4])
    return {**hit, "start": hit["start"] + left, "end": hit["start"] + left + len(text), "text": text}


def remember(cache, key, value):
    cache[key] = value
    cache.move_to_end(key)
    if len(cache) > 64:
        cache.popitem(last=False)


class ManualService:
    """One immutable corpus/index revision per instance. Reload by replacing the instance."""

    def __init__(self, encoder=None, ranker=None, *, always_rank=False):
        self.docs = checked_docs()
        self.index = manual_index(self.docs, 128, 24)
        self.encoder = encoder
        self.ranker = ranker
        self.always_rank = always_rank
        self.vectors = OrderedDict()
        self.hits = OrderedDict()
        self.compacted = OrderedDict()
        self.lock = RLock()

    def isolated_cache(self):
        """Share the immutable index and model handles, with separate query history."""
        scoped = copy(self)
        scoped.hits = OrderedDict()
        scoped.compacted = OrderedDict()
        scoped.vectors = OrderedDict()
        return scoped

    def vector(self, question):
        if question not in self.vectors:
            remember(self.vectors, question, self.encoder.embed_query(question))
        self.vectors.move_to_end(question)
        return self.vectors[question]

    def search(self, question: str, *, compact=True):
        question = question.strip()
        if not 1 <= len(question) <= 2000:
            raise ValueError("Enter a question of 1 to 2000 characters")
        use_ranker = self.ranker and (self.always_rank or re.search(r"\band\b", question, re.I))
        route = "pair_ranker" if use_ranker else "lexical"
        key = (route, question)
        with self.lock:
            cache = "miss"
            if key in self.hits:
                cache = "exact"
            elif self.encoder:
                # Only harmless courtesy-prefix changes may share evidence. Preserve options,
                # negation, identifiers, order and case even when embeddings are close.
                canonical = question.removeprefix("Please ").removeprefix("please ")
                for old in reversed(self.hits):
                    if old[0] == route and old[1].removeprefix("Please ").removeprefix("please ") == canonical:
                        if max(len(question), len(old[1])) > 400:
                            break
                        a, b = self.vector(question), self.vector(old[1])
                        if sum(x*y for x,y in zip(a,b,strict=True)) >= 0.95:
                            key, cache = old, "semantic"
                        break
            if cache == "miss":
                hits = retrieve(question, self.index, self.docs, parent=True,
                                ranker=self.ranker if route == "pair_ranker" else None)
                remember(self.hits, key, hits)
            self.hits.move_to_end(key)
            hits = self.hits[key]
            compact_key = (key, question)
            if compact and compact_key in self.compacted:
                self.compacted.move_to_end(compact_key)
                passages = [dict(p) for p in self.compacted[compact_key]]
            else:
                passages = []
                for hit in hits:
                    h = compress(question, hit) if compact else hit
                    passages.append({k: h[k] for k in ("doc_id", "start", "end", "text")} |
                                    {"url": self.docs[h["doc_id"]]["source_url"]})
                if compact:
                    remember(self.compacted, compact_key, [dict(p) for p in passages])
        return {"cache": cache, "route": route, "passages": passages, "provider_calls": 0}
