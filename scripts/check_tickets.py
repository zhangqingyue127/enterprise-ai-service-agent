"""Read-only independent SQL audit of the M2.1 synthetic snapshot."""

import argparse
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from enterprise_agent.db.store import DEFAULT_DB, ROOT, connection


TRUTH = ROOT / "evaluation/m2_1_ticket_truth.json"


def inspect_ticket(path: Path, ticket_id: str) -> dict:
    with connection(path, readonly=True) as db:
        db.execute("BEGIN")
        row = db.execute("SELECT * FROM tickets WHERE ticket_id=?", (ticket_id,)).fetchone()
        if row is None:
            raise ValueError(f"Unknown ticket ID: {ticket_id}")
        documents = db.execute("""SELECT d.doc_id,d.title,d.source_url,d.revision FROM documents d
            JOIN ticket_documents td USING(doc_id) WHERE td.ticket_id=? ORDER BY d.doc_id""", (ticket_id,))
        comments = db.execute("""SELECT role,body,created_at FROM ticket_comments WHERE ticket_id=?
                                 ORDER BY created_at,comment_id""", (ticket_id,))
        return {**dict(row), "documents": list(map(dict, documents)), "comments": list(map(dict, comments))}


def audit(path: Path) -> dict:
    with connection(path, readonly=True) as db:
        db.execute("BEGIN")
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite integrity or foreign-key validation failed.")
        stored = db.execute("SELECT manifest_json FROM seed_manifest WHERE id=1").fetchone()
        if not stored:
            raise ValueError("The database has no seed manifest.")
        manifest = json.loads(stored[0])
        end = date.fromisoformat(manifest["as_of_date"]) + timedelta(days=1)
        lower, upper = (f"{d}T00:00:00Z" for d in (end - timedelta(days=30), end))
        latest = db.execute("""SELECT count(*) FROM tickets WHERE provenance='synthetic'
                               AND (created_at >= ? OR resolved_at >= ?)""", (upper, upper)).fetchone()[0]
        bad_comments = db.execute("""SELECT count(*) FROM ticket_comments c JOIN tickets t USING(ticket_id)
            WHERE t.provenance='synthetic' AND (c.created_at < t.created_at OR c.created_at >= ?
            OR c.created_at > t.resolved_at)""", (upper,)).fetchone()[0]
        if latest or bad_comments:
            raise ValueError("Synthetic incident or comment violates the snapshot timeline.")
        counts = dict(db.execute("""SELECT status,count(*) FROM tickets WHERE provenance='synthetic'
                                    GROUP BY status ORDER BY status"""))
        linked = db.execute("""SELECT count(DISTINCT d.ticket_id) FROM ticket_documents d
                               JOIN tickets t USING(ticket_id) WHERE t.provenance='synthetic'""").fetchone()[0]
        comment_count = db.execute("""SELECT count(*) FROM ticket_comments JOIN tickets USING(ticket_id)
                                      WHERE provenance='synthetic'""").fetchone()[0]
        docs = db.execute("SELECT count(*) FROM documents").fetchone()[0]
        if (sum(counts.values()), linked, comment_count, docs) != (
            manifest["tickets"], manifest["linked_tickets"], manifest["comments"], manifest["documents"]
        ):
            raise ValueError("Row counts differ from the recorded seed manifest.")
        grouped = db.execute("""SELECT category, count(*) AS created, count(resolved_at) AS completed,
            sum(CAST(strftime('%s',resolved_at) AS INTEGER) - CAST(strftime('%s',created_at) AS INTEGER)) AS resolution_seconds
            FROM tickets WHERE provenance='synthetic' AND created_at >= ? AND created_at < ?
            GROUP BY category ORDER BY category""", (lower, upper))
        return {"seed": manifest["seed"], "tickets": sum(counts.values()), "documents": docs,
                "linked": linked, "unlinked": sum(counts.values())-linked, "comments": comment_count,
                "as_of_date": manifest["as_of_date"], "statuses": counts, "created_from": lower,
                "created_before": upper, "last_30_days_by_category": [dict(row) for row in grouped]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--ticket", help="Inspect a single ticket with its source links and comment history.")
    args = parser.parse_args()
    try:
        if args.ticket:
            result = inspect_ticket(args.db, args.ticket)
        else:
            result = audit(args.db)
            if (result["seed"], result["tickets"]) == (42, 100) and result != json.loads(TRUTH.read_text(encoding="utf-8")):
                raise ValueError("The canonical dataset differs from its independent SQL reference.")
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"Ticket audit failed: {exc}\n")
