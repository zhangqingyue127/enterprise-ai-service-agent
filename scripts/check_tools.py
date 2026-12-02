"""Exercise the four M2.2 tools offline with the real index and a disposable ticket database."""

import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from enterprise_agent.agent.tools import ToolRegistry
from enterprise_agent.db.seed import seed_tickets
from enterprise_agent.db.store import ROOT, connection
from enterprise_agent.rag.github_docs import PROCESSED


def main() -> None:
    truth = json.loads((ROOT / "evaluation/m2_1_ticket_truth.json").read_text(encoding="utf-8"))
    records = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "tickets.sqlite3"
        seed_tickets(path)
        registry = ToolRegistry(path)

        def call(name, params, **context):
            result = registry.execute(name, params, **context)
            records.append({"tool": name, "arguments": params, "result": result.model_dump()})
            if not result.ok:
                raise RuntimeError(f"{name}: {result.error_code} · {result.message}")
            return result.data

        query = "Which username in the SSH success greeting identifies the authenticated account?"
        found = call("search_knowledge", {"query": query, "top_k": 3, "category": "ssh"})
        documents = {d["doc_id"]: d for d in map(json.loads, (ROOT / PROCESSED).read_text(encoding="utf-8").splitlines())}
        expanded = call("search_knowledge", {"query":query, "top_k":10, "category":"ssh"})
        positive = call("search_knowledge", {"query":"How do I tell which username was authenticated over SSH?",
                                             "top_k":3, "category":"ssh"})
        for result in (found, expanded, positive):
            for passage in result.passages:
                doc = documents[passage.doc_id]
                assert doc["category"] == "ssh" and doc["content"][passage.start:passage.end] == passage.text
        anchor = "Verify that the resulting message contains your username."
        def supporting_sources(result):
            return [p.source_id for p in result.passages if anchor in p.text]
        coverage = {"original_at_3":supporting_sources(found), "original_at_10":supporting_sources(expanded),
                    "alternate_at_3":supporting_sources(positive)}
        assert coverage["alternate_at_3"], "The known positive query lost its supporting passage."
        empty = call("search_knowledge", {"query": query, "top_k": 3, "category": "python_env"})
        assert empty.retrieved_chunks == 0 and not empty.passages
        ticket = call("query_tickets", {"ticket_id": "SYN-0002"})
        assert ticket.rows[0].doc_ids == ["ghdocs-about-ssh"]
        filtered = call("query_tickets", {"category": "ssh", "date_from":"2026-10-29",
                                         "date_to":"2026-11-28","limit": 2})
        assert filtered.total_matched == 10 and filtered.truncated and len(filtered.rows) == 2
        for metric in ("count", "mean_resolution_hours"):
            analysis = call("analyze_tickets", {"group_by":"category", "metric":metric})
            for actual, expected in zip(analysis.groups, truth["last_30_days_by_category"], strict=True):
                assert (actual.group, actual.matched) == (expected["category"], expected["created"])
                if metric == "count":
                    assert actual.value == expected["created"]
                else:
                    assert actual.denominator == expected["completed"]
                    assert abs(actual.value - expected["resolution_seconds"] / 3600 / actual.denominator) < 1e-9
        def counts():
            with connection(path, readonly=True) as db:
                return dict(db.execute("SELECT 'tickets',count(*) FROM tickets UNION ALL SELECT 'drafts',count(*) FROM approvals"))
        before = counts()
        params = {"title":"Check SSH account selection", "description":"The greeting showed an unexpected username.",
                  "priority":"P3","category":"ssh","doc_ids":[p.doc_id for p in positive.passages if anchor in p.text]}
        context = {"thread_id":"offline-review-thread","request_id":"offline-review-turn"}
        first = call("create_ticket_draft", params, **context)
        second = call("create_ticket_draft", params, **context)
        after = counts()
        assert before == {"tickets":100,"drafts":0} and after == {"tickets":100,"drafts":1}
        assert first.action_id == second.action_id and first.draft_hash == second.draft_hash
    directory = ROOT / "runs/m2_2_tools" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory.mkdir(parents=True)
    (directory / "results.json").write_text(json.dumps(
        {"provider_calls":0,"before":before,"after":after,"username_rule_sources":coverage,"calls":records},indent=2), encoding="utf-8")
    print(f"{len(records)} calls. {before} -> {after}. Username rule: {coverage}. Records: {directory.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
