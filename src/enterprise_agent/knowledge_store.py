"""Durable FIFO queue and transactional full-text index for small departmental collections."""

import hashlib
import struct
import subprocess
import sys
import re
from pathlib import Path
from uuid import uuid4

from filelock import FileLock, Timeout

from enterprise_agent.db.store import connection
from enterprise_agent.rag.embeddings import DIMENSION, REVISION
from enterprise_agent.rag.fusion import reciprocal_rank_fusion


class KnowledgeStore:
    def __init__(self, path: Path, encoder=None):
        self.encoder = encoder
        self.path = path
        self.worker_lock = FileLock(str(path) + '.worker.lock')
        with connection(path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY, department TEXT NOT NULL, subject TEXT NOT NULL,
                    document TEXT NOT NULL, content TEXT, state TEXT NOT NULL DEFAULT 'queued',
                    revision TEXT, error TEXT);
                CREATE INDEX IF NOT EXISTS pending_tasks ON tasks(state);
                CREATE TABLE IF NOT EXISTS pdf_inputs (
                    task TEXT PRIMARY KEY REFERENCES tasks(id), payload BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS versions (
                    department TEXT NOT NULL, document TEXT NOT NULL, revision TEXT NOT NULL,
                    content TEXT NOT NULL, PRIMARY KEY(department, document, revision));
                CREATE TABLE IF NOT EXISTS index_format (id INTEGER PRIMARY KEY CHECK(id=1), revision TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS vectors (passage INTEGER PRIMARY KEY, embedding BLOB NOT NULL);
                CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(
                    department UNINDEXED, document UNINDEXED, revision UNINDEXED, body);
            """)
            expected = ("bge:" + REVISION if encoder else "lexical") + "/chars400-overlap40-v1"
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute("INSERT OR IGNORE INTO index_format VALUES(1,?)", (expected,))
                if db.execute("SELECT revision FROM index_format WHERE id=1").fetchone()[0] != expected:
                    raise ValueError("Index mode or revision changed. Use a new knowledge store or restore a matching backup.")
                db.commit()
            except Exception:
                db.rollback()
                raise

    def historical(self, department, document, revision):
        with connection(self.path, readonly=True) as db:
            row = db.execute("SELECT content FROM versions WHERE department=? AND document=? AND revision=?",
                             (department, document, revision)).fetchone()
        return row[0] if row else None

    def submit(self, department, subject, document, content, *, pdf=None):
        task = uuid4().hex
        with connection(self.path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM tasks WHERE state='queued'").fetchone()[0] >= 64:
                raise OverflowError("Document queue is full.")
            db.execute("INSERT INTO tasks(id,department,subject,document,content) VALUES(?,?,?,?,?)",
                       (task, department, subject, document, content))
            if pdf is not None:
                db.execute("INSERT INTO pdf_inputs VALUES(?,?)", (task, pdf))
        return task

    def advance(self):
        # One active consumer per host. Process death releases the OS lock and leaves the job queued.
        with connection(self.path, readonly=True) as db:
            if not db.execute("SELECT 1 FROM tasks WHERE state='queued' LIMIT 1").fetchone():
                return False
        try:
            with self.worker_lock.acquire(timeout=0):
                return self.process_next()
        except Timeout:
            return False

    def process_next(self):
        with connection(self.path) as db, db:
            task = db.execute("SELECT * FROM tasks WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
            if not task:
                return False
            key = (task["department"], task["document"])
            content = task["content"]
            attachment = db.execute("SELECT payload FROM pdf_inputs WHERE task=?", (task["id"],)).fetchone()
            if attachment:
                try:
                    parsed = subprocess.run([sys.executable, "-m", "enterprise_agent.pdf_worker"],
                                            input=attachment[0], capture_output=True, check=True, timeout=45)
                    content = parsed.stdout.decode("utf-8")
                except (subprocess.SubprocessError, OSError, UnicodeError) as exc:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("DELETE FROM pdf_inputs WHERE task=?", (task["id"],))
                    db.execute("UPDATE tasks SET state='failed',error=? WHERE id=?",
                               ("PDF extraction failed: " + type(exc).__name__, task["id"]))
                    return True
            revision = hashlib.sha256(content.encode()).hexdigest() if content is not None else None
            current = db.execute("SELECT revision FROM passages WHERE department=? AND document=? LIMIT 1", key).fetchone()
            if not current or current[0] != revision:
                chunks = [content[i:i+400] for i in range(0, len(content), 360)] if content else []
                total = db.execute("SELECT count(*) FROM passages WHERE department=? AND document<>?", key).fetchone()[0]
                if total + len(chunks) > 4096:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("DELETE FROM pdf_inputs WHERE task=?", (task["id"],))
                    db.execute("UPDATE tasks SET state='failed',error='Department passage limit exceeded',content=NULL WHERE id=?",
                               (task["id"],))
                    return True
                try:
                    embeddings = self.encoder.embed_documents(chunks) if self.encoder and chunks else []
                    packed = [struct.pack(f"<{DIMENSION}f", *vector) for vector in embeddings]
                    if self.encoder and len(packed) != len(chunks):
                        raise ValueError("Unexpected embedding count")
                except (RuntimeError, ValueError, struct.error) as exc:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("DELETE FROM pdf_inputs WHERE task=?", (task["id"],))
                    db.execute("UPDATE tasks SET state='failed',error=?,content=NULL WHERE id=?",
                               ("Embedding failed: " + type(exc).__name__, task["id"]))
                    return True
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM vectors WHERE passage IN (SELECT rowid FROM passages WHERE department=? AND document=?)", key)
                db.execute("DELETE FROM passages WHERE department=? AND document=?", key)
                if content is not None:
                    db.execute("INSERT OR IGNORE INTO versions VALUES(?,?,?,?)", (*key, revision, content))
                    for ordinal, chunk in enumerate(chunks):
                        passage = db.execute("INSERT INTO passages VALUES(?,?,?,?)", (*key, revision, chunk)).lastrowid
                        if packed:
                            db.execute("INSERT INTO vectors VALUES(?,?)", (passage, packed[ordinal]))
            if not db.in_transaction:
                db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM pdf_inputs WHERE task=?", (task["id"],))
            db.execute("UPDATE tasks SET state='completed',revision=?,content=NULL WHERE id=?", (revision, task["id"]))
        return True

    def status(self, department, subject, task):
        with connection(self.path, readonly=True) as db:
            row = db.execute("SELECT id,document,revision,state,error FROM tasks WHERE id=? AND department=? AND subject=?",
                             (task, department, subject)).fetchone()
        return dict(row) if row else None

    def search(self, department, question):
        words = re.findall(r"[^\W_]+", question, re.UNICODE)[:32]
        if not words:
            return []
        expr = " OR ".join('"' + word + '"' for word in words)
        with connection(self.path, readonly=True) as db:
            db.execute("BEGIN")
            sparse = [dict(row) for row in db.execute("""
                SELECT rowid AS chunk_id, document AS doc_id, revision, body AS text, -rank AS score
                FROM passages WHERE passages MATCH ? AND department=? ORDER BY rank,rowid LIMIT 20
                """, (expr, department))]
            if self.encoder is None:
                return sparse[:5]
            # Exact cosine on a bounded department index. BGE vectors are unit-normalized.
            import numpy as np
            offsets = self.encoder.offsets(question)
            query = question[:offsets[479][1]] if len(offsets) > 480 else question
            vector = np.asarray(self.encoder.embed_query(query), dtype=np.float32)
            dense = []
            for row in db.execute("""SELECT p.rowid AS chunk_id, document AS doc_id, revision, body AS text, embedding
                                     FROM passages p JOIN vectors v ON v.passage=p.rowid WHERE department=?""", (department,)):
                hit = dict(row)
                hit["score"] = 1.0 - float(vector @ np.frombuffer(hit.pop("embedding"), dtype="<f4"))
                dense.append(hit)
            dense.sort(key=lambda hit: (hit["score"], hit["chunk_id"]))
            return reciprocal_rank_fusion(dense[:20], sparse, 5)
