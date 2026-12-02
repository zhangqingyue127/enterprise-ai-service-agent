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
