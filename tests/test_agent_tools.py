import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from enterprise_agent.agent.tools import definitions
from enterprise_agent.cli import main
from enterprise_agent.db.store import APPLICATION_ID, connection, migrate


def test_allowlist_and_strict_arguments(registry):
    schemas = {d.name: d.parameters for d in definitions()}
    assert set(schemas) == {"search_knowledge","query_tickets","analyze_tickets","create_ticket_draft"}
    assert all(s["additionalProperties"] is False for s in schemas.values())
    assert registry.execute("approve_action", {}).error_code == "UNKNOWN_TOOL"
    assert registry.execute("create_ticket_draft", {"state":"approved"}).error_code == "INVALID_ARGUMENTS"
    assert registry.execute("query_tickets", {"limit":"1"}).error_code == "INVALID_ARGUMENTS"
    assert registry.execute("search_knowledge", {"query":"  "}).error_code == "INVALID_ARGUMENTS"
    assert registry.execute("search_knowledge", {"query":"SSH","top_k":11}).error_code == "INVALID_ARGUMENTS"
    assert registry.execute("analyze_tickets", {"metric":"count","group_by":"arbitrary_column"}).error_code == "INVALID_ARGUMENTS"


@pytest.mark.parametrize("bounds", [
    {"date_from":"2026-02-29"}, {"date_from":"2026-01-01","date_to":"2026-01-01"},
    {"date_from":"2020-01-01","date_to":"2022-01-01"}, {"date_from":"9999-12-31"},
])
def test_bounds_reject_invalid_dates(registry, bounds):
    assert registry.execute("query_tickets", bounds).error_code == "INVALID_ARGUMENTS"


def test_query_boundaries_order_exact_match_and_escaped_wildcards(registry):
    dates = {"date_from":"2026-10-29", "date_to":"2026-11-28"}
    matches = registry.execute("query_tickets", {**dates,"limit":1}).data
    assert matches.total_matched == 2 and matches.truncated and matches.rows[0].ticket_id == "a"
    assert matches.rows[0].doc_ids == ["a"]
    assert "description" not in matches.rows[0].model_dump()
    exact = registry.execute("query_tickets", {"ticket_id":"early"}).data
    assert exact.rows[0].description == "Support request"
    assert registry.execute("query_tickets", {**dates,"ticket_id":"early"}).error_code == "NOT_FOUND"
    for literal in ["%", "_", "100%_"]:
        hits = registry.execute("query_tickets", {"keyword": literal}).data
        assert [t.ticket_id for t in hits.rows] == ["b"]
    assert not registry.execute("query_tickets", {"keyword":"' OR 1=1 --"}).data.rows


def test_aggregate_known_denominator_empty_sets_and_null_only_group(registry):
    args = {"group_by":"status","metric":"mean_resolution_hours"}
    result = registry.execute("analyze_tickets", args).data
    assert (result.date_from,result.date_to) == ("2026-10-29","2026-11-28")
    assert (result.overall.value,result.overall.denominator,result.overall.missing) == (2.0,1,1)
    assert [(g.group,g.value) for g in result.groups] == [("open",None),("resolved",2.0)]
    empty = {**args, "date_from":"2024-01-01","date_to":"2024-01-02"}
    assert registry.execute("analyze_tickets", empty).data.overall.value is None
    assert registry.execute("analyze_tickets", {**empty,"metric":"count"}).data.overall.value == 0


DRAFT = {"title":" SSH setup ", "description":"Check the SSH key.", "category":"ssh", "priority":"P3", "doc_ids":["b","a","a"]}


def test_draft_retry_conflict_expiry_and_no_ticket_insert(registry):
    def call(args=DRAFT, thread="thread", request="request"):
        return registry.execute("create_ticket_draft", args, thread_id=thread, request_id=request)
    assert call(thread=None).error_code == "CONTEXT_REQUIRED"
    assert call({**DRAFT,"doc_ids":["unknown"]}).error_code == "UNKNOWN_DOCUMENT"
    assert call({**DRAFT,"thread_id":"other"}).error_code == "INVALID_ARGUMENTS"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda _: call().data, range(2)))
    assert first.action_id == second.action_id and first.draft.doc_ids == ["a","b"] and first.draft.title == "SSH setup"
    assert call({**DRAFT, "title":"different"}).error_code == "REQUEST_CONFLICT"
    with connection(registry.db_path) as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 4
        row, = db.execute("SELECT * FROM approvals")
        assert row["state"] == "pending" and row["ticket_id"] is None
        assert hashlib.sha256(row["draft_json"].encode()).hexdigest() == first.draft_hash
        db.execute("UPDATE approvals SET created_at='2020-01-01T00:00:00Z',expires_at='2020-01-01T00:30:00Z'")
    assert call().error_code == "ACTION_CLOSED"
    assert call(thread="another").data.action_id != first.action_id


def test_cli_and_legacy_schema_upgrade(registry, capsys):
    with connection(registry.db_path) as db:
        db.execute("DROP TABLE approvals")  # Reconstruct the previous schema in this temporary fixture.
        db.execute("PRAGMA user_version=1")
    assert registry.execute("query_tickets", {}).error_code == "DB_VERSION"
    with connection(registry.db_path) as db, db:
        db.execute("BEGIN IMMEDIATE")
        migrate(db)
        assert db.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
    assert main(["tool","query_tickets","--db",str(registry.db_path),"--args",'{"ticket_id":"a"}']) == 0
    response = json.loads(capsys.readouterr().out)
    assert response["trace_id"] and response["data"]["rows"][0]["doc_ids"] == ["a"]
    assert main(["tool","query_tickets","--args","oops"]) == 1
    assert json.loads(capsys.readouterr().out)["error_code"] == "INVALID_ARGUMENTS"
