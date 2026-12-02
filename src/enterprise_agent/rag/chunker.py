"""Section-aware fixture chunks with offsets into the normalized source text."""

import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from hashlib import sha256

from enterprise_agent.rag.loader import DocumentRecord


SPLITTER_VERSION = "atx-lexical-v1"
TOKEN = re.compile(r"\w+|[^\w\s]")
HEADING = re.compile(r" {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True)
class ChunkConfig:
    max_tokens: int = 384
    overlap: int = 64

    def __post_init__(self) -> None:
        if not 0 <= self.overlap < self.max_tokens:
            raise ValueError("Chunk size must be positive and overlap must be in [0, chunk size).")


@dataclass(frozen=True)
class ChunkRecord:
    chunk_id: str
    doc_id: str
    title: str
    section_path: tuple[str, ...]
    text: str
    ordinal: int
    char_start: int
    char_end: int
    token_count: int
    source_url: str
    revision: str
    language: str
    category: str
    page_start: int | None = None
    page_end: int | None = None


def _sections(doc: DocumentRecord) -> Iterator[tuple[tuple[str, ...], int, int]]:
    if doc.source_path.endswith(".txt"):
        yield (doc.title,), 0, len(doc.content)
        return

    headings: list[tuple[int, str]] = []
    section = (doc.title,)
    start = offset = 0
    open_fence = ""
    for line in doc.content.splitlines(keepends=True):
        end = offset + len(line)
        body = line.rstrip("\n")
        fence = FENCE.fullmatch(body)
        if fence:
            marker, suffix = fence.groups()
            if not open_fence:
                open_fence = marker
            elif marker.startswith(open_fence) and not suffix.strip():
                open_fence = ""
        elif not open_fence and (heading := HEADING.fullmatch(body)):
            yield section, start, offset
            level = len(heading[1])
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, heading[2].strip()))
            section = tuple(title for _, title in headings)
            start = end
        offset = end
    yield section, start, offset


def split_document(
    doc: DocumentRecord, config: ChunkConfig = ChunkConfig(), *,
    offsets: Callable[[str], list[tuple[int, int]]] | None = None,
    splitter_version: str = SPLITTER_VERSION,
) -> Iterator[ChunkRecord]:
    """Window section bodies by token offsets while preserving exact source slices."""
    if offsets is not None and splitter_version == SPLITTER_VERSION:
        raise ValueError("A model tokenizer needs its own splitter version.")
    prefix = f"{doc.doc_id}/{doc.revision}/{doc.content_sha256}/{splitter_version}/{config.max_tokens}/{config.overlap}"
    ordinal = 0
    for section, start, end in _sections(doc):
        if offsets is None:
            spans = [match.span() for match in TOKEN.finditer(doc.content, start, end)]
        else:
            spans = [(start + a, start + b) for a, b in offsets(doc.content[start:end])]
        first = 0
        while first < len(spans):
            stop = min(first + config.max_tokens, len(spans))
            left, right = spans[first][0], spans[stop - 1][1]
            count = stop - first
            if offsets is not None:
                # A standalone slice starting inside a WordPiece word can retokenize differently.
                count = len(offsets(doc.content[left:right]))
                while count > config.max_tokens:
                    stop -= 1
                    if stop <= first:
                        raise ValueError("A source token cannot fit in the chunk window.")
                    right = spans[stop - 1][1]
                    count = len(offsets(doc.content[left:right]))
            identity = sha256(f"{prefix}/{ordinal}".encode("utf-8")).hexdigest()
            yield ChunkRecord(
                chunk_id=f"chunk-{identity}", doc_id=doc.doc_id, title=doc.title,
                section_path=section, text=doc.content[left:right], ordinal=ordinal,
                char_start=left, char_end=right, token_count=count,
                source_url=doc.source_url, revision=doc.revision,
                language=doc.language, category=doc.category,
            )
            ordinal += 1
            if stop == len(spans):
                break
            first = max(first + 1, stop - config.overlap)
    if not ordinal:
        raise ValueError(f"No section body to chunk: {doc.source_path}")


def map_citations(evidence: Sequence[ChunkRecord]) -> dict[str, ChunkRecord]:
    """Assign source labels in caller-supplied order for this evidence set only."""
    return {f"[S{index}]": chunk for index, chunk in enumerate(evidence, start=1)}
