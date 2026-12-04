"""Check local BGE incremental updates, PDF ingestion and knowledge-store recovery."""

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from enterprise_agent.knowledge_store import KnowledgeStore
from enterprise_agent.rag.embeddings import BGEEncoder, MODEL_DIR
from enterprise_agent.rag.index import ROOT


def main():
    encoder = BGEEncoder(ROOT / MODEL_DIR)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        index = KnowledgeStore(root / "source.sqlite3", encoder)
        pdf = (ROOT / "data/media/support-profiles.pdf").read_bytes()
        job = index.submit("ops", "support", "profiles", None, pdf=pdf)
        assert index.advance()
        result = index.status("ops", "support", job)
        assert result["state"] == "completed", result
        evidence = index.search("ops", "Gateway retry delay cache limit")
        assert any("35 seconds" in hit["text"] and hit["dense_rank"] for hit in evidence)
        assert not index.search("sales", "Gateway retry delay")
        raw = index.historical("ops", "profiles", result["revision"])
        with closing(sqlite3.connect(index.path)) as db, closing(sqlite3.connect(root / "restored.sqlite3")) as backup:
            db.backup(backup)
        reopened = KnowledgeStore(root / "restored.sqlite3", encoder)
        assert reopened.search("ops", "Gateway retry delay") == index.search("ops", "Gateway retry delay")
        assert reopened.historical("ops", "profiles", result["revision"]) == raw
        reopened.submit("ops", "support", "profiles", None)
        assert reopened.advance() and not reopened.search("ops", "Gateway retry delay")
        reopened.submit("ops", "support", "profiles", raw)
        assert reopened.advance()
        assert reopened.search("ops", "Gateway retry delay")[0]["revision"] == result["revision"]
        print("Verified local PDF extraction, BGE/FTS5 retrieval, department isolation, backup, deletion and rollback.")


if __name__ == "__main__":
    main()
