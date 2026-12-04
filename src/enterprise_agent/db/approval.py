"""Human review of immutable ticket drafts in the local SQLite database."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from enterprise_agent.agent.contracts import CreateTicketDraft, ToolError
from enterprise_agent.db.postgres import PostgresTickets
from enterprise_agent.db.repository import encode_draft, transaction
from enterprise_agent.llm import Contract


Decision = Literal["approve", "reject"]
State = Literal["pending", "committed", "rejected", "expired"]


class TicketReview(Contract):
    action_id: str
    thread_id: str
    draft_hash: str
    expires_at: str
    state: State
    ticket_id: str | None
    decided_at: str | None
    draft: CreateTicketDraft
    destination: str
    operation: str = "Create one open service ticket and its document links."


def _load(db: sqlite3.Connection, path: Path, thread_id: str, action_id: str) -> TicketReview:
    row = db.execute("SELECT * FROM approvals WHERE action_id=? AND thread_id=?", (action_id, thread_id)).fetchone()
    if row is None:
        raise ToolError("ACTION_NOT_FOUND", "No such action in this thread.")
    try:
        draft = CreateTicketDraft.model_validate_json(row["draft_json"])
        payload, digest = encode_draft(draft)
        if payload != row["draft_json"] or digest != row["draft_hash"]:
            raise ValueError("Draft integrity check failed.")
        # Only this format can be compared chronologically with a UTC decision timestamp.
        expiry = datetime.strptime(row["expires_at"], "%Y-%m-%dT%H:%M:%SZ")
        if expiry.strftime("%Y-%m-%dT%H:%M:%SZ") != row["expires_at"]:
            raise ValueError("Invalid expiry.")
        return TicketReview(action_id=action_id, thread_id=thread_id, draft_hash=digest, expires_at=row["expires_at"],
                            state=row["state"], ticket_id=row["ticket_id"], decided_at=row["decided_at"],
                            draft=draft, destination=path.schema if isinstance(path, PostgresTickets) else str(path.resolve()))
    except (ValueError, TypeError) as exc:
        raise ToolError("INVALID_RECORD", "The stored approval record failed validation.") from exc


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def review_ticket(path: Path, thread_id: str, action_id: str) -> TicketReview:
    with transaction(path) as db:
        review = _load(db, path, thread_id, action_id)
        if review.state == "pending" and review.expires_at <= _utc_now():
            review.state = "expired"
        return review


def decide_ticket(path: Path, thread_id: str, action_id: str, draft_hash: str, decision: Decision) -> TicketReview:
    """Recheck the displayed version under a write lock and commit the whole decision once."""
    if decision not in ("approve", "reject"):
        raise ToolError("INVALID_DECISION", "Choose approve or reject.")
    return _apply(path, thread_id, action_id, draft_hash, decision)


def reconcile_ticket(path: Path, thread_id: str, action_id: str, draft_hash: str) -> TicketReview:
    """Recover a durable decision or mark a timed-out draft expired; never authorize a ticket."""
    return _apply(path, thread_id, action_id, draft_hash, None)


def _apply(path: Path, thread_id: str, action_id: str, draft_hash: str, decision: Decision | None) -> TicketReview:
    with transaction(path, write=True) as db:
        review = _load(db, path, thread_id, action_id)
        if draft_hash != review.draft_hash:
            raise ToolError("STALE_DRAFT", "The supplied hash does not match the stored draft.")
        wanted = "committed" if decision == "approve" else "rejected"
        if review.state == wanted or review.state == "expired" or (decision is None and review.state != "pending"):
            return review
        if review.state != "pending":
            raise ToolError("DECISION_CONFLICT", f"The action was already {review.state}.")
        now = _utc_now()
        if review.expires_at <= now:
            db.execute("UPDATE approvals SET state='expired' WHERE action_id=?", (action_id,))
        elif decision is None:
            raise ToolError("NEEDS_APPROVAL", "A human decision is required for this pending draft.")
        elif decision == "reject":
            db.execute("UPDATE approvals SET state='rejected', decided_at=? WHERE action_id=?", (now, action_id))
        else:
            d = review.draft
            ticket_id = "TKT-" + uuid4().hex
            db.execute("UPDATE approvals SET state='approved', decided_at=? WHERE action_id=?", (now, action_id))
            db.execute("""INSERT INTO tickets(ticket_id,title,description,category,priority,status,created_at,provenance)
                          VALUES(?,?,?,?,?,'open',?,'demo_user')""",
                       (ticket_id, d.title, d.description, d.category, d.priority, now))
            db.executemany("INSERT INTO ticket_documents(ticket_id,doc_id) VALUES(?,?)",
                           [(ticket_id, doc_id) for doc_id in d.doc_ids])
            db.execute("UPDATE approvals SET state='committed', ticket_id=? WHERE action_id=?", (ticket_id, action_id))
        return _load(db, path, thread_id, action_id)
