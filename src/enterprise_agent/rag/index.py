"""Build and reopen the local dense index for the owner-reviewed corpus."""

import json
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from enterprise_agent.rag.chunker import ChunkConfig, split_document
from enterprise_agent.rag.embeddings import BGEEncoder, DIMENSION, FILES, MAX_LENGTH, MODEL, QUERY_PREFIX, REVISION
from enterprise_agent.rag.github_docs import PROCESSED
from enterprise_agent.rag.loader import DocumentRecord


ROOT = Path(__file__).resolve().parents[3]
INDEX_DIR = Path("data/indexes/chroma")
CORPUS_SHA = "2f15380888b7a9e302fd4dbebd2778e8b4e5937a3fe4683ea3b1f13b4af25387"
SPLITTER = "atx-bge-wordpiece-v1/" + FILES["tokenizer.json"][1]
CONFIG = ChunkConfig(384, 64)


def fingerprint(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def index_profile(root: Path) -> dict:
    digest = sha256((root / PROCESSED).read_bytes()).hexdigest()
    if digest != CORPUS_SHA:
        raise ValueError("Corpus changed since owner review. Verify the frozen snapshot.")
    return {
        "corpus_sha256": digest, "model": MODEL, "model_revision": REVISION,
        "weights_sha256": FILES["onnx/model_int8.onnx"][1], "tokenizer_blob": FILES["tokenizer.json"][1],
        "dimension": DIMENSION, "metric": "cosine", "pooling": "CLS", "normalization": "L2",
        "max_model_tokens": MAX_LENGTH, "query_prefix": QUERY_PREFIX, "splitter": SPLITTER,
        "chunk_config": asdict(CONFIG), "document_input": "section path joined by ' > ', LF, exact chunk text",
        "versions": {name: version(name) for name in ("chromadb", "onnxruntime", "tokenizers", "numpy")},
    }


def client(directory: Path):
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(path=str(directory), settings=Settings(anonymized_telemetry=False))


@contextmanager
def open_index(root: Path):
    profile = index_profile(root)
    target = root / INDEX_DIR
    if not (target / "manifest.json").is_file() or not (target / "chroma.sqlite3").is_file():
        raise ValueError("Index is missing or incomplete. Run build-index.")
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    signature = fingerprint(profile)
    if manifest["profile"] != profile or manifest["collection"] != "github-" + signature:
        raise ValueError("Index profile mismatch. The stored collection cannot serve this encoder or corpus.")
    with client(target) as db:
        from chromadb.errors import NotFoundError
        try:
            collection = db.get_collection(manifest["collection"], embedding_function=None)
        except NotFoundError as exc:
            raise ValueError("The collection recorded in the index manifest is missing.") from exc
        if (collection.metadata != {"profile_sha256": signature}
                or collection.configuration["hnsw"]["space"] != "cosine"
                or collection.count() != manifest["chunk_count"]
                or fingerprint(sorted(collection.get(include=[])["ids"])) != manifest["chunk_ids_hash"]):
            raise ValueError("Stored Chroma collection does not match its manifest.")
        yield collection, manifest


def build_index(root: Path, encoder: BGEEncoder) -> dict:
    profile = index_profile(root)
    target = root / INDEX_DIR
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        signature = fingerprint(profile)
        documents = [DocumentRecord(**json.loads(line)) for line in
                     (root / PROCESSED).read_text(encoding="utf-8").splitlines()]
        chunks = [chunk for doc in documents for chunk in split_document(
            doc, CONFIG, offsets=encoder.offsets, splitter_version=SPLITTER)]
        inputs = [" > ".join(c.section_path) + "\n" + c.text for c in chunks]
        ids = [c.chunk_id for c in chunks]
        manifest = {
            "profile": profile, "collection": "github-" + signature, "document_count": len(documents),
            "chunk_count": len(chunks), "chunk_ids_hash": fingerprint(sorted(ids)),
            "max_body_tokens": max(c.token_count for c in chunks),
            "max_input_tokens": max(len(encoder.tokenizer.encode(t).ids) for t in inputs),
        }
        # Publish only a closed, complete database. Concurrent builders verify the winner.
        with TemporaryDirectory(dir=target.parent, prefix=".building-") as work:
            stage = Path(work) / "index"
            with client(stage) as db:
                collection = db.create_collection(manifest["collection"], embedding_function=None,
                    metadata={"profile_sha256": signature}, configuration={"hnsw": {"space": "cosine"}})
                metadata = [{
                    "doc_id": c.doc_id, "title": c.title, "section": " > ".join(c.section_path),
                    "url": c.source_url, "revision": c.revision, "category": c.category,
                    "start": c.char_start, "end": c.char_end, "ordinal": c.ordinal,
                } for c in chunks]
                collection.add(ids=ids, documents=[c.text for c in chunks],
                               embeddings=encoder.embed_documents(inputs), metadatas=metadata)
                if collection.count() != len(ids):
                    raise ValueError("Incomplete index build.")
            (stage / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            try:
                stage.rename(target)
            except OSError:
                if not target.exists():
                    raise
    with open_index(root) as (_, manifest):
        return manifest


def validate_query(question: str, top_k: int) -> None:
    if not question.strip() or len(question) > 4000 or not 1 <= top_k <= 20:
        raise ValueError("Use a nonempty query of up to 4000 characters and top-k between 1 and 20.")


def search(collection, encoder: BGEEncoder, question: str, top_k: int = 5, *, category: str | None = None) -> list[dict]:
    validate_query(question, top_k)
    result = collection.query(query_embeddings=[encoder.embed_query(question.strip())],
                              n_results=min(top_k, collection.count()),
                              include=["distances", "documents", "metadatas"],
                              **({"where": {"category": category}} if category is not None else {}))
    matches = zip(result["ids"][0], result["metadatas"][0], result["distances"][0], result["documents"][0], strict=True)
    return [
        {"rank": rank, "chunk_id": cid, **meta, "text": body, "strategy": "dense",
         "score_type": "cosine_distance", "score": distance, "cosine_distance": distance}
        for rank, (cid, meta, distance, body) in enumerate(sorted(matches, key=lambda row: (row[2], row[0])), 1)
    ]
