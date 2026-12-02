"""Versioned business schema. Migration and seeding share the caller's transaction."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB = ROOT / "data/runtime/tickets.sqlite3"
APPLICATION_ID = 0x544B5453  # TKTS
SCHEMA_VERSION = 2


@contextmanager
def connection(path: Path, *, readonly: bool = False, existing: bool = False):
    if not readonly and not existing:
        path.parent.mkdir(parents=True, exist_ok=True)
    mode = "ro" if readonly else ("rw" if existing else "rwc")
    uri = path.resolve().as_uri() + "?mode=" + mode
    db = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        yield db
    finally:
        db.close()


def migrate(db: sqlite3.Connection) -> None:
    if not db.in_transaction:
        raise ValueError("Schema migration requires an active write transaction.")
    app = db.execute("PRAGMA application_id").fetchone()[0]
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if (app, version) == (APPLICATION_ID, SCHEMA_VERSION):
        return
    empty = app == 0 and version == 0 and not db.execute(
        "SELECT 1 FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' LIMIT 1").fetchone()
    if not empty and (app != APPLICATION_ID or version != 1):
        raise ValueError("Unrecognized ticket database or unsupported schema version.")
    # executescript() can commit an existing transaction. Execute each complete
    # migration statement here so schema and seed data can roll back together.
    for filename in ("001_tickets.sql", "002_approvals.sql")[version:]:
        statement = ""
        for line in Path(__file__).with_name(filename).read_text(encoding="utf-8").splitlines(True):
            statement += line
            if sqlite3.complete_statement(statement):
                db.execute(statement)
                statement = ""
        if statement.strip():
            raise ValueError("Incomplete SQL migration.")
    db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
