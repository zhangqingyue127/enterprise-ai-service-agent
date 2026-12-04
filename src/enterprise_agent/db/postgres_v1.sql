CREATE TABLE documents (
    doc_id TEXT PRIMARY KEY NOT NULL,
    title TEXT NOT NULL,
    source_url TEXT NOT NULL,
    revision TEXT NOT NULL
);

CREATE TABLE tickets (
    ticket_id TEXT PRIMARY KEY NOT NULL,
    title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 120),
    description TEXT NOT NULL CHECK(length(trim(description)) BETWEEN 1 AND 2000),
    category TEXT NOT NULL CHECK(category IN ('git','ssh','access','python_env','dependencies','internal_policy','other')),
    priority TEXT NOT NULL CHECK(priority IN ('P1','P2','P3','P4')),
    status TEXT NOT NULL CHECK(status IN ('open','in_progress','resolved','closed')),
    created_at TEXT NOT NULL CHECK(created_at ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$'),
    resolved_at TEXT CHECK(resolved_at ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$'),
    resolution TEXT,
    provenance TEXT NOT NULL CHECK(provenance IN ('synthetic','demo_user')),
    CHECK(resolved_at IS NULL OR resolved_at >= created_at),
    CHECK((status IN ('open','in_progress') AND resolved_at IS NULL AND resolution IS NULL)
       OR (status IN ('resolved','closed') AND resolved_at IS NOT NULL AND resolution IS NOT NULL AND length(trim(resolution)) > 0))
);

CREATE TABLE ticket_documents (
    ticket_id TEXT NOT NULL REFERENCES tickets(ticket_id),
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    PRIMARY KEY(ticket_id, doc_id)
);

CREATE TABLE ticket_comments (
    comment_id TEXT PRIMARY KEY NOT NULL,
    ticket_id TEXT NOT NULL REFERENCES tickets(ticket_id),
    role TEXT NOT NULL CHECK(role IN ('reporter','support')),
    body TEXT NOT NULL CHECK(length(trim(body)) > 0),
    created_at TEXT NOT NULL CHECK(created_at ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$')
);

CREATE TABLE seed_manifest (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    manifest_json TEXT NOT NULL
);

CREATE INDEX idx_tickets_category_date ON tickets(category, created_at);
CREATE INDEX idx_tickets_status_date ON tickets(status, created_at);
CREATE INDEX idx_comments_ticket ON ticket_comments(ticket_id, created_at);
CREATE TABLE approvals (
    action_id TEXT PRIMARY KEY NOT NULL,
    thread_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    draft_json TEXT NOT NULL,
    draft_hash TEXT NOT NULL CHECK(length(draft_hash) = 64),
    state TEXT NOT NULL CHECK(state IN ('pending','approved','rejected','committed','expired')),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL CHECK(expires_at > created_at),
    decided_at TEXT,
    ticket_id TEXT UNIQUE REFERENCES tickets(ticket_id),
    UNIQUE(thread_id, request_id),
    CHECK((state = 'committed') = (ticket_id IS NOT NULL))
);
