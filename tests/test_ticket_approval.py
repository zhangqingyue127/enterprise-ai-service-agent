import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from enterprise_agent.agent.contracts import ToolError
from enterprise_agent.cli import main
from enterprise_agent.db import approval
from enterprise_agent.db.approval import decide_ticket, review_ticket
from enterprise_agent.db.store import connection


@pytest.fixture
def draft(registry):
    data = {"title": "Review SSH access", "description": "Please check my key.", "category": "access",
            "priority": "P3", "doc_ids": ["b", "a"]}
    return registry.execute("create_ticket_draft", data, thread_id="owner", request_id="one").data


def decision(path, draft, choice="approve"):
    return decide_ticket(path, draft.thread_id, draft.action_id, draft.draft_hash, choice)


def saved(path):
    with connection(path, readonly=True) as db:
        state, ticket_id, decided_at = db.execute("SELECT state,ticket_id,decided_at FROM approvals").fetchone()
        count = db.execute("SELECT count(*) FROM tickets WHERE provenance='demo_user'").fetchone()[0]
        return state, ticket_id, decided_at, count


def test_preview_describes_exact_operation_without_mutating(registry, draft):
    path = registry.db_path
    preview = review_ticket(path, "owner", draft.action_id)
    assert preview.draft == draft.draft and preview.draft_hash == draft.draft_hash
    assert preview.destination == str(path.resolve()) and "open service ticket" in preview.operation
    assert saved(path) == ("pending", None, None, 0)


def test_concurrent_confirm_and_late_replay_write_one_ticket(registry, draft, monkeypatch):
    path = registry.db_path
    ready = Barrier(2)
    def confirm():
        ready.wait(timeout=5)
        return decision(path, draft)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(confirm) for _ in range(2)]
        first, second = [job.result() for job in jobs]
    assert first.state == "committed" and first == second and first.ticket_id
    monkeypatch.setattr(approval, "_utc_now", lambda: "2099-01-01T00:00:00Z")
    assert decision(path, draft) == first
    assert saved(path) == ("committed", first.ticket_id, first.decided_at, 1)
    row = registry.execute("query_tickets", {"ticket_id": first.ticket_id}).data.rows[0]
    assert (row.title, row.description, row.category, row.priority, row.doc_ids) == (
        draft.draft.title, draft.draft.description, "access", "P3", ["a", "b"])
    assert (row.status, row.provenance, row.resolution) == ("open", "demo_user", None)
    with pytest.raises(ToolError, match="already committed"):
        decision(path, draft, "reject")


def test_reject_then_revise_invalidates_old_action(registry, draft):
    path = registry.db_path
    rejected = decision(path, draft, "reject")
    assert rejected.state == "rejected" and decision(path, draft, "reject") == rejected
    assert saved(path) == ("rejected", None, rejected.decided_at, 0)
    revised = registry.execute("create_ticket_draft", {**draft.draft.model_dump(), "priority": "P2"},
                               thread_id="owner", request_id="two").data
    assert revised.action_id != draft.action_id and revised.draft_hash != draft.draft_hash
    with pytest.raises(ToolError, match="already rejected"):
        decision(path, draft)
    with pytest.raises(ToolError, match="hash"):
        decide_ticket(path, "owner", revised.action_id, draft.draft_hash, "approve")


@pytest.mark.parametrize("choice", ["approve", "reject"])
def test_expiry_at_exact_boundary_persists_without_inserting(registry, draft, monkeypatch, choice):
    path = registry.db_path
    monkeypatch.setattr(approval, "_utc_now", lambda: draft.expires_at)
    assert review_ticket(path, "owner", draft.action_id).state == "expired"
    assert saved(path) == ("pending", None, None, 0)
    assert decision(path, draft, choice).state == "expired"
    assert decision(path, draft).state == "expired" and saved(path) == ("expired", None, None, 0)


def test_wrong_context_tamper_and_model_request_cannot_decide(registry, draft):
    path = registry.db_path
    for thread, action, digest, choice, code in [
        ("other", draft.action_id, draft.draft_hash, "approve", "ACTION_NOT_FOUND"),
        ("owner", "unknown", draft.draft_hash, "approve", "ACTION_NOT_FOUND"),
        ("owner", draft.action_id, "0" * 64, "reject", "STALE_DRAFT"),
        ("owner", draft.action_id, draft.draft_hash, "auto", "INVALID_DECISION"),
    ]:
        with pytest.raises(ToolError) as exc:
            decide_ticket(path, thread, action, digest, choice)
        assert exc.value.code == code
    for name in ("decide_ticket", "review-ticket", "approve_action", "commit_approved_ticket"):
        assert registry.execute(name, {}).error_code == "UNKNOWN_TOOL"
    with connection(path) as db:
        db.execute("UPDATE approvals SET draft_json=replace(draft_json,'Please check my key.','Changed content.')")
    with pytest.raises(ToolError) as exc:
        decision(path, draft)
    assert exc.value.code == "INVALID_RECORD" and saved(path) == ("pending", None, None, 0)


def test_write_failure_rolls_back_ticket_links_and_decision(registry, draft):
    path = registry.db_path
    with connection(path) as db:
        db.execute("""CREATE TRIGGER fail_link BEFORE INSERT ON ticket_documents WHEN NEW.doc_id='b'
                      BEGIN SELECT RAISE(ABORT, 'simulated link failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="simulated link failure"):
        decision(path, draft)
    assert saved(path) == ("pending", None, None, 0)
    with connection(path) as db:
        assert db.execute("SELECT count(*) FROM ticket_documents").fetchone()[0] == 1  # existing fixture link
        db.execute("DROP TRIGGER fail_link")
    assert decision(path, draft).state == "committed"


def test_racing_approve_and_reject_have_one_winner(registry, draft):
    path = registry.db_path
    ready = Barrier(2)
    def decide(choice):
        ready.wait(timeout=5)
        try:
            return decision(path, draft, choice).state
        except ToolError as exc:
            return exc.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(decide, ["approve", "reject"]))
    state, _, _, count = saved(path)
    assert sorted(results) == sorted([state, "DECISION_CONFLICT"])
    assert (state, count) in {("committed", 1), ("rejected", 0)}


def test_cli_requires_the_reviewed_hash_and_defaults_to_preview(registry, draft, capsys):
    argv = ["review-ticket", "--thread-id", "owner", "--db", str(registry.db_path), "--action-id", draft.action_id]
    assert main(argv) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["state"] == "pending"
    assert main([*argv, "--decision", "approve"]) == 1
    assert json.loads(capsys.readouterr().err)["error_code"] == "HASH_REQUIRED"
    assert saved(registry.db_path) == ("pending", None, None, 0)
    assert main([*argv, "--decision", "reject", "--draft-hash", preview["draft_hash"]]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "rejected"
