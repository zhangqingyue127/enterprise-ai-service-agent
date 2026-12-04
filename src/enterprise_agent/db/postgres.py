"""Pooled PostgreSQL ticket storage. The local demo uses one private schema per identity."""

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path

from enterprise_agent.db.store import connection


class Record(tuple):
    """Expose named columns and tuple iteration as used by the ticket repository."""

    def __new__(cls, names, values):
        item = super().__new__(cls, values)
        item.names = names
        return item

    def keys(self):
        return self.names

    def __getitem__(self, key):
        return super().__getitem__(self.names.index(key) if isinstance(key, str) else key)


def records(cursor):
    names = tuple(col.name for col in cursor.description or ())
    return lambda values: Record(names, values)


class Session:
    def __init__(self, db):
        self.db = db

    def execute(self, query, params=()):
        return self.db.execute(query.replace("?", "%s"), params or None)

    def executemany(self, query, rows):
        with self.db.cursor() as cur:
            cur.executemany(query.replace("?", "%s"), rows)


@dataclass(frozen=True)
class PostgresTickets:
    pool: object
    schema: str

    @classmethod
    def for_owner(cls, pool, department: str, subject: str):
        digest = hashlib.sha256(f"{department}/{subject}".encode()).hexdigest()
        return cls(pool, "account_" + digest[:48])

    @contextmanager
    def session(self, *, write=False, bootstrap=False):
        from psycopg import sql
        with self.pool.connection() as db, db.transaction():
            db.row_factory = records
            if write:
                # Approval replay and initial imports are serialized per owner, across processes.
                db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (self.schema,))
            if bootstrap:
                db.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self.schema)))
            db.execute(sql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(sql.Identifier(self.schema)))
            yield Session(db)

    def initialize(self, seed: Path):
        from psycopg import sql
        with self.session(write=True, bootstrap=True) as pg:
            pg.execute("CREATE TABLE IF NOT EXISTS service_metadata (version INTEGER PRIMARY KEY)")
            version = pg.execute("SELECT version FROM service_metadata").fetchall()
            if version:
                if version != [(1,)]:
                    raise ValueError("Unsupported PostgreSQL ticket schema version.")
                return
            pg.execute(Path(__file__).with_name("postgres_v1.sql").read_text(encoding="utf-8-sig"))
            tables = ("documents", "tickets", "ticket_documents", "ticket_comments", "seed_manifest", "approvals")
            with connection(seed, readonly=True) as source:
                source.execute("BEGIN")
                for name in tables:
                    cursor = source.execute("SELECT * FROM " + name)
                    columns = [field[0] for field in cursor.description]
                    stmt = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                        sql.Identifier(name), sql.SQL(",").join(map(sql.Identifier, columns)),
                        sql.SQL(",").join(sql.Placeholder() for _ in columns))
                    with pg.db.cursor() as dest:
                        dest.executemany(stmt, (tuple(row) for row in cursor))
            pg.execute("INSERT INTO service_metadata VALUES(1)")
