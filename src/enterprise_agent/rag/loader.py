"""Load the explicitly listed, project-authored English fixtures."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, ValidationError


NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class FixtureSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]*\.(md|txt)$")]
    title: NonEmptyText
    category: Literal["git", "ssh", "access", "python_env", "dependencies", "internal_policy", "other"]
    revision: NonEmptyText
    content_sha256: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    license: NonEmptyText


@dataclass(frozen=True)
class DocumentRecord:
    doc_id: str
    title: str
    content: str
    category: str
    source_path: str  # Fixture filename or published article path.
    source_url: str
    revision: str
    content_sha256: str
    license: str
    language: str = "en"
    provenance: str = "synthetic_policy"
    retrieved_at: str | None = None  # UTC timestamp for acquired content.


def _read_local(root: Path, filename: str) -> str:
    path = (root / filename).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Missing or out-of-root fixture file: {filename}")
    with path.open("rb") as stream:
        raw = stream.read(65_537)
    if len(raw) > 65_536:
        raise ValueError(f"Fixture file exceeds 64 KiB: {filename}")
    try:
        return raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid UTF-8 in {filename}") from exc


def load_fixtures(directory: Path) -> list[DocumentRecord]:
    root = directory.resolve()
    manifest = TypeAdapter(Annotated[list[FixtureSpec], Field(min_length=1, max_length=32)])
    try:
        entries = manifest.validate_json(_read_local(root, "manifest.json"))
    except ValidationError as exc:
        error = exc.errors(include_input=False, include_context=False)[0]
        raise ValueError(f"Invalid manifest.json at {error['loc']}: {error['type']}") from exc
    documents = []
    seen_files: set[str] = set()
    seen_hashes: dict[str, str] = {}
    for entry in entries:
        name = entry.filename
        if name in seen_files:
            raise ValueError(f"Duplicate fixture path: {name}")
        content = _read_local(root, name)
        if not content.strip():
            raise ValueError(f"Empty fixture: {name}")
        digest = sha256(content.encode("utf-8")).hexdigest()
        if digest != entry.content_sha256:
            raise ValueError(f"Content hash differs from manifest.json: {name}")
        if digest in seen_hashes:
            raise ValueError(f"Duplicate fixture content: {seen_hashes[digest]} and {name}")
        seen_files.add(name)
        seen_hashes[digest] = name
        identity = sha256(f"fixture/{name}".encode("utf-8")).hexdigest()
        documents.append(DocumentRecord(
            doc_id=f"doc-{identity}", title=entry.title, content=content, category=entry.category,
            source_path=name, source_url=(root / name).as_uri(),
            revision=entry.revision, content_sha256=digest, license=entry.license,
        ))
    return documents
