import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from enterprise_agent.db.seed import TEMPLATES, seed_tickets
from enterprise_agent.db.store import ROOT, connection, migrate
from enterprise_agent.rag.github_docs import PROCESSED
from scripts.check_tickets import TRUTH, audit, inspect_ticket


@pytest.fixture
def seeded(tmp_path):
    if not (ROOT / PROCESSED).is_file():
        pytest.skip("The ticket seed needs the reviewed local corpus.")
    path = tmp_path / "tickets.sqlite3"
    manifest = seed_tickets(path)
    return path, manifest


def test_seed_matches_frozen_manifest_and_independent_sql(seeded):
    path, manifest = seeded
    assert manifest == json.loads((ROOT / "data/manifests/ticket_seed.json").read_text(encoding="utf-8"))
    assert audit(path) == json.loads(TRUTH.read_text(encoding="utf-8"))
    assert inspect_ticket(path, "SYN-0002")["documents"][0]["doc_id"] == "ghdocs-about-ssh"
    assert inspect_ticket(path, "SYN-0099")["resolution"] is None
    assert inspect_ticket(path, "SYN-0099")["documents"] == []
    with pytest.raises(ValueError, match="Unknown ticket"):
        inspect_ticket(path, "missing")


def test_seed_preserves_user_rows_and_detects_changed_synthetic_data(seeded):
    path, manifest = seeded
    with connection(path) as db:
        db.execute("""INSERT INTO tickets(ticket_id,title,description,category,priority,status,created_at,provenance)
                   VALUES('LOCAL-1','Monitor','Waiting for review','other','P4','open','2026-11-30T10:00:00Z','demo_user')""")
    assert seed_tickets(path) == manifest
    assert inspect_ticket(path, "LOCAL-1")["title"] == "Monitor"
    with pytest.raises(ValueError, match="different seed"):
        seed_tickets(path, seed=7)
    with connection(path) as db:
        db.execute("UPDATE tickets SET title='Changed by reader' WHERE ticket_id='SYN-0001'")
    with pytest.raises(ValueError, match="differ from their manifest"):
        seed_tickets(path)
    assert inspect_ticket(path, "SYN-0001")["title"] == "Changed by reader"


def test_concurrent_first_seed_produces_one_snapshot(seeded, tmp_path):
    path = tmp_path / "parallel.sqlite3"
    with ThreadPoolExecutor(max_workers=2) as pool:
        manifests = list(pool.map(seed_tickets, [path, path]))
    assert manifests == [seeded[1], seeded[1]]
    assert audit(path)["tickets"] == 100


@pytest.mark.parametrize("column,value", [
    ("status", "waiting"), ("priority", "P0"), ("category", "unclassified"),
    ("resolved_at", "2000-01-01T00:00:00Z"), ("resolved_at", None), ("resolution", ""),
    ("created_at", "2026-02-30T11:45:00Z"),
])
def test_temporal_and_domain_constraints(seeded, column, value):
    with connection(seeded[0]) as db, pytest.raises(sqlite3.IntegrityError):
        db.execute(f"UPDATE tickets SET {column}=? WHERE ticket_id='SYN-0001'", (value,))


def test_foreign_keys_and_comment_timeline(seeded):
    path, _ = seeded
    with connection(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO ticket_documents VALUES ('SYN-0001','no-such-document')")
        db.execute("UPDATE ticket_comments SET created_at='2000-01-01T00:00:00Z' WHERE ticket_id='SYN-0001'")
    with pytest.raises(ValueError, match="timeline"):
        audit(path)


def test_migration_rejects_unknown_databases(tmp_path):
    with connection(tmp_path / "existing.sqlite3") as db:
        db.execute("CREATE TABLE existing(id INTEGER)")
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(ValueError, match="Unrecognized"):
            migrate(db)
        db.rollback()
        assert db.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchone()[0] == "existing"


def test_failed_seed_rolls_back_schema_and_rows(seeded, tmp_path):
    root = tmp_path / "alternate"
    for file in (PROCESSED, TEMPLATES):
        dest = root / file
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT / file).read_bytes())
    templates = json.loads((root / TEMPLATES).read_text(encoding="utf-8"))
    templates[-1]["category"] = "invalid"
    (root / TEMPLATES).write_text(json.dumps(templates), encoding="utf-8")
    path = tmp_path / "rollback.sqlite3"
    with pytest.raises(sqlite3.IntegrityError):
        seed_tickets(path, root=root)
    with connection(path, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM sqlite_schema").fetchone()[0] == 0
        assert db.execute("PRAGMA user_version").fetchone()[0] == 0
