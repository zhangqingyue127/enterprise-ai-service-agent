"""Build the versioned English ticket seed from reviewed, local document evidence."""

import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from enterprise_agent.db.store import DEFAULT_DB, ROOT, connection, migrate
from enterprise_agent.rag.github_docs import PROCESSED
from enterprise_agent.rag.index import CORPUS_SHA


TEMPLATES = Path("data/fixtures/tickets/fault_templates.json")
AS_OF = datetime(2026, 11, 27, 23, 59, tzinfo=timezone.utc)
PROJECTS = ("Atlas", "Beacon", "Cobalt", "Delta", "Elm", "Flint", "Grove", "Harbor", "Iris")
UNLINKED = (
    ("other", "Build workstation handover", "A spare build workstation has no handover record. Which inventory team owns it?"),
    ("internal_policy", "Offline lab packaging checklist", "The lab needs its current packaging checklist before handing over a release."),
    ("access", "Training machine access review", "A shared training machine needs a local access review. The reviewer has not been assigned."),
)


def stamp(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_inputs(root: Path):
    corpus = (root / PROCESSED).read_bytes()
    if digest(corpus) != CORPUS_SHA:
        raise ValueError("The ticket templates require the reviewed document snapshot.")
    docs = {d["doc_id"]: d for d in map(json.loads, corpus.splitlines())}
    raw = (root / TEMPLATES).read_text(encoding="utf-8").encode()
    templates = json.loads(raw)
    if len(templates) != len({t["id"] for t in templates}) or not 8 <= len(templates) <= 12:
        raise ValueError("Expected 8 to 12 distinct fault templates.")
    for t in templates:
        doc = docs.get(t["doc_id"])
        if not doc or not t["source_quote"].strip() or t["source_quote"] not in doc["content"]:
            raise ValueError(f"Source evidence is missing for template {t['id']}.")
    return docs, templates, digest(raw)


def seed_tickets(path: Path = DEFAULT_DB, count: int = 100, seed: int = 42, *, root: Path = ROOT) -> dict:
    if not 1 <= count <= 1000:
        raise ValueError("Ticket count must be between 1 and 1000.")
    docs, templates, template_hash = load_inputs(root)
    rng = random.Random(seed)
    tickets, links, comments = [], [], []
    for i in range(count):
        family = templates[i % len(templates)]
        title, description, category = family["title"], family["description"], family["category"]
        status = "resolved" if i < len(templates) else rng.choices(
            ("open", "in_progress", "resolved", "closed"), weights=(15, 20, 45, 20))[0]
        linked = not (count >= 20 and i >= count - len(UNLINKED))
        if linked and i >= len(templates):
            cycle = i // len(templates) - 1
            project = PROJECTS[cycle % len(PROJECTS)]
            title = f"{project} checkout · {title}"
            description += f" The issue was reported during setup of the {project} workspace."
        if not linked:
            category, title, description = UNLINKED[i - (count - len(UNLINKED))]
            status = "open"
        finished = status in {"closed", "resolved"}
        latest = AS_OF - timedelta(minutes=rng.randrange(90 * 24 * 60))
        created = latest - timedelta(minutes=rng.randint(30, 72 * 60))
        ticket_id = f"SYN-{i+1:04d}"
        tickets.append((ticket_id, title, description, category, rng.choices(
            ("P1", "P2", "P3", "P4"), weights=(5, 25, 50, 20))[0], status, stamp(created),
            stamp(latest) if finished else None, family["resolution"] if finished else None, "synthetic"))
        if linked:
            links.append((ticket_id, family["doc_id"]))
        if finished:
            body = family["resolution"]
        elif status == "in_progress":
            body = "Support is checking the reported symptom against the linked article."
        elif linked:
            body = "The reporter requested help reproducing this issue in the affected checkout."
        else:
            body = "The reporter is waiting for the responsible internal team to confirm the next step."
        comments.append((ticket_id + "-01", ticket_id, "support" if status != "open" else "reporter", body, stamp(latest)))

    documents = sorted((d["doc_id"], d["title"], d["source_url"], d["revision"]) for d in docs.values())
    rows = (documents, tickets, links, comments)
    snapshot_hash = digest(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode())
    # This describes the frozen seed row format, independent of later application migrations.
    manifest = dict(schema_version=1, generator_version=1, as_of_date=AS_OF.date().isoformat(),
                    timezone="UTC", seed=seed, documents=len(documents), templates=len(templates), tickets=count,
                    linked_tickets=len(links), unlinked_tickets=count-len(links), comments=len(comments),
                    corpus_sha256=CORPUS_SHA, templates_sha256=template_hash, rows_sha256=snapshot_hash)
    with connection(path) as db, db:
        db.execute("BEGIN IMMEDIATE")
        migrate(db)
        existing = db.execute("SELECT manifest_json FROM seed_manifest WHERE id=1").fetchone()
        if existing:
            if json.loads(existing[0]) != manifest:
                raise ValueError("This database contains a different seed snapshot. Choose a separate --db file.")
            actual = (
                db.execute("SELECT doc_id,title,source_url,revision FROM documents ORDER BY doc_id"),
                db.execute("SELECT * FROM tickets WHERE provenance='synthetic' ORDER BY ticket_id"),
                db.execute("SELECT td.* FROM ticket_documents td JOIN tickets USING(ticket_id) WHERE provenance='synthetic' ORDER BY ticket_id,doc_id"),
                db.execute("SELECT tc.* FROM ticket_comments tc JOIN tickets USING(ticket_id) WHERE provenance='synthetic' ORDER BY comment_id"),
            )
            if any([tuple(row) for row in query] != expected for query, expected in zip(actual, rows, strict=True)):
                raise ValueError("Stored seed rows differ from their manifest. Existing data was preserved.")
            return manifest
        db.executemany("INSERT INTO documents(doc_id,title,source_url,revision) VALUES(?,?,?,?)", documents)
        db.executemany("""INSERT INTO tickets(ticket_id,title,description,category,priority,status,created_at,
                          resolved_at,resolution,provenance) VALUES(?,?,?,?,?,?,?,?,?,?)""", tickets)
        db.executemany("INSERT INTO ticket_documents(ticket_id,doc_id) VALUES(?,?)", links)
        db.executemany("INSERT INTO ticket_comments(comment_id,ticket_id,role,body,created_at) VALUES(?,?,?,?,?)", comments)
        db.execute("INSERT INTO seed_manifest(id,manifest_json) VALUES(1,?)", (json.dumps(manifest, sort_keys=True),))
    return manifest
