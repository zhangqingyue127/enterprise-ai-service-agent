"""Ticket reads, SQL aggregates and pending drafts. All filters use bound values."""

import hashlib
import json
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from enterprise_agent.agent.contracts import (
    Aggregate, Analysis, AnalyzeTickets, CreateTicketDraft, DateWindow, Group, PendingDraft,
    QueryTickets, TicketMatches, TicketRecord, TicketSummary, ToolError,
)
from enterprise_agent.db.postgres import PostgresTickets
from enterprise_agent.db.store import APPLICATION_ID, SCHEMA_VERSION, connection


GROUP_COLUMNS = {"category": "category", "status": "status", "priority": "priority"}


@contextmanager
def transaction(path: Path | PostgresTickets, *, write: bool = False):
    if isinstance(path, PostgresTickets):
        with path.session(write=write) as db:
            yield db
        return
    if not path.is_file():
        raise ToolError("DB_MISSING", "Initialize the ticket database with seed-tickets.")
    with connection(path, readonly=not write, existing=True) as db, db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if (db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID
                or db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION):
            raise ToolError("DB_VERSION", "Use the ticket database and apply migrations with seed-tickets.")
        yield db


def reference_day(db) -> date:
    row = db.execute("SELECT manifest_json FROM seed_manifest WHERE id=1").fetchone()
    if row is None:
        raise ToolError("DB_UNSEEDED", "The ticket database has no reference date. Run seed-tickets.")
    try:
        return date.fromisoformat(json.loads(row[0])["as_of_date"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ToolError("DB_METADATA", "The ticket snapshot reference date is invalid.") from exc


def window(args: DateWindow, reference: date, default_days: int) -> tuple[str, str]:
    span = timedelta(days=366)
    lower = date.fromisoformat(args.date_from) if args.date_from else None
    upper = date.fromisoformat(args.date_to) if args.date_to else None
    try:
        if lower is None and upper is None:
            upper = reference + timedelta(days=1)
            lower = upper - timedelta(days=default_days)
        elif lower is None:
            lower = upper - span
        elif upper is None:
            upper = lower + span
    except OverflowError as exc:
        raise ToolError("INVALID_ARGUMENTS", "The date range exceeds supported calendar dates.") from exc
    return lower.isoformat(), upper.isoformat()


def query_tickets(path: Path | PostgresTickets, args: QueryTickets, *, include_recent: bool = False) -> TicketMatches:
    with transaction(path) as db:
        ref = reference_day(db)
        filters, values = [], []
        lower = upper = None
        if not args.ticket_id or args.date_from or args.date_to:
            lower, upper = window(args, ref, 366)
            filters.append("created_at >= ?")
            values.append(lower + "T00:00:00Z")
            if include_recent and not args.date_from and not args.date_to:
                upper = None
            else:
                filters.append("created_at < ?")
                values.append(upper + "T00:00:00Z")
        for column, value in (("ticket_id", args.ticket_id), ("category", args.category), ("status", args.status)):
            if value is not None:
                filters.append(column + " = ?")
                values.append(value)
        if args.keyword:
            escaped = args.keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            filters.append("(title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')")
            values.extend(["%" + escaped + "%"] * 2)
        where = " WHERE " + " AND ".join(filters)
        total = db.execute("SELECT count(*) FROM tickets" + where, values).fetchone()[0]
        if args.ticket_id and total == 0:
            raise ToolError("NOT_FOUND", "No ticket matches the ID and supplied filters.")
        columns = "ticket_id,title,category,priority,status,created_at,resolved_at,provenance"
        if args.ticket_id:
            columns += ",description,resolution"
        records = list(db.execute("SELECT " + columns + " FROM tickets" + where
                                  + " ORDER BY created_at DESC,ticket_id ASC LIMIT ?", (*values, args.limit)))
        linked = {row["ticket_id"]: [] for row in records}
        if linked:
            placeholders = ",".join("?" for _ in linked)
            for ticket_id, doc_id in db.execute("SELECT ticket_id,doc_id FROM ticket_documents WHERE ticket_id IN ("
                                                + placeholders + ") ORDER BY ticket_id,doc_id", tuple(linked)):
                linked[ticket_id].append(doc_id)
        rows, output_bytes = [], 0
        record_type = TicketRecord if args.ticket_id else TicketSummary
        for row in records:
            record = record_type(**dict(row), doc_ids=linked[row["ticket_id"]])
            output_bytes += len(record.model_dump_json().encode())
            if output_bytes > 20_000:
                break
            rows.append(record)
        return TicketMatches(rows=rows, total_matched=total, truncated=len(rows) < total,
                             date_from=lower, date_to=upper, as_of_date=ref.isoformat())


def aggregate(metric: str, matched: int, completed: int, seconds: int) -> Aggregate:
    if metric == "count":
        return Aggregate(value=matched, matched=matched, denominator=matched, missing=0)
    return Aggregate(value=seconds / (3600 * completed) if completed else None,
                     matched=matched, denominator=completed, missing=matched-completed)


def analyze_tickets(path: Path, args: AnalyzeTickets) -> Analysis:
    with transaction(path) as db:
        ref = reference_day(db)
        lower, upper = window(args, ref, 30)
        column = GROUP_COLUMNS[args.group_by]
        duration = ("EXTRACT(EPOCH FROM (resolved_at::timestamptz - created_at::timestamptz))::bigint"
                    if isinstance(path, PostgresTickets) else "strftime('%s',resolved_at) - strftime('%s',created_at)")
        records = db.execute(f"""SELECT {column},count(*),count(resolved_at),
            coalesce(sum({duration}),0)
            FROM tickets WHERE created_at >= ? AND created_at < ?
            GROUP BY {column} ORDER BY {column}""", (lower + "T00:00:00Z", upper + "T00:00:00Z"))
        groups = []
        matched = completed = seconds = 0
        for key, n, used, elapsed in records:
            groups.append(Group(group=key, **aggregate(args.metric, n, used, elapsed).model_dump()))
            matched += n
            completed += used
            seconds += elapsed
    return Analysis(groups=groups, overall=aggregate(args.metric, matched, completed, seconds),
                    metric=args.metric, group_by=args.group_by, date_from=lower, date_to=upper, as_of_date=ref.isoformat())


def encode_draft(draft: CreateTicketDraft) -> tuple[str, str]:
    data = draft.model_dump()
    data["doc_ids"] = sorted(set(draft.doc_ids))
    payload = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return payload, hashlib.sha256(payload.encode()).hexdigest()


def prepare_ticket(path: Path, args: CreateTicketDraft, thread_id: str | None, request_id: str | None) -> PendingDraft:
    if not all(isinstance(v, str) and v.strip() and len(v) <= 128 for v in (thread_id, request_id)):
        raise ToolError("CONTEXT_REQUIRED", "Draft creation requires application thread and request identifiers.")
    payload, digest = encode_draft(args)
    draft = CreateTicketDraft.model_validate_json(payload)
    with transaction(path, write=True) as db:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        created = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        existing = db.execute("""SELECT action_id,draft_hash,state,expires_at FROM approvals
                                 WHERE thread_id=? AND request_id=?""", (thread_id, request_id)).fetchone()
        if existing:
            if existing["draft_hash"] != digest:
                raise ToolError("REQUEST_CONFLICT", "This request ID already identifies a different draft.")
            if existing["state"] != "pending" or existing["expires_at"] <= created:
                raise ToolError("ACTION_CLOSED", "This draft is no longer available for approval.")
            action_id, expires = existing["action_id"], existing["expires_at"]
        else:
            if draft.doc_ids:
                marks = ",".join("?" for _ in draft.doc_ids)
                found = db.execute("SELECT count(*) FROM documents WHERE doc_id IN (" + marks + ")", draft.doc_ids).fetchone()[0]
                if found != len(draft.doc_ids):
                    raise ToolError("UNKNOWN_DOCUMENT", "At least one linked document does not exist.")
            action_id = uuid4().hex
            expires = (now + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
            db.execute("""INSERT INTO approvals(action_id,thread_id,request_id,draft_json,draft_hash,state,created_at,expires_at)
                          VALUES(?,?,?,?,?,'pending',?,?)""", (action_id, thread_id, request_id, payload, digest, created, expires))
    return PendingDraft(action_id=action_id, thread_id=thread_id, draft_hash=digest, expires_at=expires, draft=draft)
