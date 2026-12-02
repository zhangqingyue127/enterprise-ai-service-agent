"""Exercise the native loop with scripted decisions, real local tools and a disposable database."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from enterprise_agent.agent.loop import NativeAgent
from enterprise_agent.agent.tools import ToolRegistry
from enterprise_agent.db.seed import seed_tickets
from enterprise_agent.db.store import ROOT, connection
from enterprise_agent.llm import FakeLLM, ModelResponse, ToolCall, ToolResult


def request(*calls: ToolCall) -> ModelResponse:
    return ModelResponse(model_id="offline-script", finish_reason="tool_calls", tool_calls=calls)


class TicketThenDocs:
    """Derive the next arguments and the selected text from actual tool replies."""

    def __init__(self):
        self.lookup = {}

    def chat(self, messages, tools=None, *, timeout=30):
        replies = [json.loads(m.content) for m in messages if isinstance(m, ToolResult)]
        if not replies:
            return request(ToolCall(id="ticket", name="query_tickets", arguments={"ticket_id": "SYN-0002"}))
        ticket = next((e for e in replies[0]["evidence"] if e["kind"] == "ticket"), None)
        selections = []
        if ticket:
            record = ticket["data"]
            if len(replies) == 1:
                self.lookup = {"query": record["resolution"], "top_k": 10}
                return request(ToolCall(id="docs", name="search_knowledge", arguments=self.lookup))
            selections.append({"ref": ticket["ref"]})
            keywords = set(re.findall(r"[a-z]{4,}", self.lookup["query"].lower()))
            candidates = [
                (len(keywords.intersection(re.findall(r"[a-z]{4,}", sentence.lower()))), passage["ref"], sentence)
                for passage in replies[1]["evidence"] if passage["data"]["doc_id"] in record["doc_ids"]
                for sentence in re.split(r"(?<=[.!?])\s+|\n+", passage["data"]["text"])
                if sentence.endswith(".") and len(sentence) <= 1200
            ]
            if candidates:
                score, ref, quote = max(candidates, key=lambda item: item[0])
                if score:
                    selections.append({"ref": ref, "quote": quote})
        status = "supported" if len(selections) == 2 else "insufficient"
        return ModelResponse(model_id="offline-script", finish_reason="stop",
                             text=json.dumps({"status": status, "selections": selections}))


def counts(path: Path) -> dict:
    with connection(path, readonly=True) as db:
        return dict(db.execute("SELECT 'tickets', COUNT(*) FROM tickets UNION ALL "
                               "SELECT 'pending', COUNT(*) FROM approvals WHERE state='pending'"))


def main() -> int:
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "tickets.sqlite3"
        seed_tickets(path)
        registry = ToolRegistry(path)
        before = counts(path)
        client = TicketThenDocs()
        lookup = NativeAgent(client, registry).run(
            "What resolved SYN-0002 and what does its linked GitHub article say about that requirement?")
        draft = ToolCall(id="draft", name="create_ticket_draft", arguments={
            "title": "Review SSH key authorization", "description": "Please check the organization's SSH key requirement.",
            "category": "ssh", "priority": "P3"})
        def attempt():
            return NativeAgent(FakeLLM([request(draft)]), registry).run(
                "Prepare a ticket draft.", thread_id="offline-thread", run_id="offline-draft", allow_draft=True)
        first, retry = attempt(), attempt()
        after = counts(path)
    expected = ("To use your SSH key with a repository owned by an organization that uses SAML single sign-on, "
                "you must authorize the key.")
    checks = {
        "two_successful_tools_in_order": [(e.name, e.ok) for e in lookup.tool_events] ==
                                         [("query_tickets", True), ("search_knowledge", True)],
        "three_scripted_model_turns": len(lookup.model_events) == 3,
        "query_derived_from_ticket": any(e.kind == "ticket" and e.data["resolution"] == client.lookup.get("query")
                                         for e in lookup.evidence.values()),
        "ticket_and_linked_source_answer": lookup.status == "COMPLETED" and expected in lookup.answer,
        "both_runs_need_approval": first.status == retry.status == "NEEDS_APPROVAL",
        "stable_action": bool(first.pending and retry.pending and first.pending.action_id == retry.pending.action_id),
        "one_pending_no_new_tickets": before == {"tickets": 100, "pending": 0} and after == {"tickets": 100, "pending": 1},
    }
    directory = ROOT / "runs/m2_3_agent" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory.mkdir(parents=True)
    report = {"mode": "scripted_model_real_tools", "external_provider_requests": 0, "checks": checks,
              "lookup_arguments": client.lookup, "lookup": lookup.model_dump(), "before": before, "after": after,
              "draft": first.model_dump(), "retry": retry.model_dump()}
    (directory / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(lookup.answer)
    print(f"Checks: {checks}\nDatabase: {before} -> {after}\nRecords: {directory.relative_to(ROOT)}")
    return int(not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
