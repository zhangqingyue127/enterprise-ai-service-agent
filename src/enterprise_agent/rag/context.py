"""Assemble bounded, source-traceable evidence from the current search only."""

import json
from collections.abc import Callable, Sequence
from urllib.parse import urlsplit

from enterprise_agent.llm import Contract


class ChunkSpan(Contract):
    chunk_id: str
    rank: int
    start: int
    end: int


class Passage(Contract):
    source_id: str
    doc_id: str
    revision: str
    section: str
    title: str
    url: str
    start: int
    end: int
    text: str
    chunks: list[ChunkSpan]


def prompt_context(passages: Sequence[Passage]) -> str:
    return json.dumps([{"id": p.source_id, "title": p.title, "section": p.section, "text": p.text}
                       for p in passages], ensure_ascii=False, separators=(",", ":"))


def _merge(hits: list[dict]) -> list[Passage]:
    passages: list[Passage] = []
    for hit in sorted(hits, key=lambda h: (h["doc_id"], h["revision"], h["start"])):
        url = urlsplit(hit["url"])
        if url.scheme != "https" or url.netloc != "docs.github.com":
            raise ValueError("The index contains an unexpected citation URL.")
        span = ChunkSpan.model_validate({k: hit[k] for k in ChunkSpan.model_fields})
        if span.start < 0 or span.end <= span.start or span.end - span.start != len(hit["text"]):
            raise ValueError("The indexed text does not match its character interval.")
        prev = passages[-1] if passages else None
        if prev and (prev.doc_id, prev.revision, prev.section) == (
                hit["doc_id"], hit["revision"], hit["section"]) and span.start <= prev.end:
            length = min(prev.end, span.end) - span.start
            offset = span.start - prev.start
            if prev.text[offset:offset + length] != hit["text"][:length]:
                raise ValueError("Overlapping source passages disagree.")
            prev.text += hit["text"][length:]
            prev.end = max(prev.end, span.end)
            prev.chunks.append(span)
        else:
            passages.append(Passage(source_id="", chunks=[span], **{k: hit[k] for k in
                ("doc_id", "revision", "section", "title", "url", "start", "end", "text")}))
    passages.sort(key=lambda p: min(c.rank for c in p.chunks))
    for i, passage in enumerate(passages, 1):
        passage.source_id = f"S{i}"
    return passages


def build_context(hits: Sequence[dict], count_tokens: Callable[[str], int],
                  budget: int = 3000) -> list[Passage]:
    selected: list[dict] = []
    passages: list[Passage] = []
    for hit in sorted(hits, key=lambda h: h["rank"]):
        trial = _merge([*selected, hit])
        if count_tokens(prompt_context(trial)) <= budget:
            selected.append(hit)
            passages = trial
    return passages
