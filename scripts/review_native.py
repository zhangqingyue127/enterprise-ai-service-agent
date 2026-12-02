"""Run opt-in native-agent development cases. Review existing results without a provider."""

import argparse
import json
from collections.abc import Sequence
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from enterprise_agent.agent.loop import SYSTEM, AgentRun, Limits, NativeAgent
from enterprise_agent.agent.tools import ToolRegistry, definitions
from enterprise_agent.db.approval import review_ticket
from enterprise_agent.db.seed import seed_tickets
from enterprise_agent.db.store import ROOT, connection
from enterprise_agent.llm import ChatMessage, LLMClient, ModelResponse, ToolDefinition
from enterprise_agent.provider import live_client


CASES = ROOT / "evaluation/m2_5_dev.json"


class Capture:
    """The provider adapter already excludes private reasoning and transport headers."""

    def __init__(self, client: LLMClient):
        self.client = client
        self.responses = []

    def chat(self, messages: Sequence[ChatMessage], tools: Sequence[ToolDefinition] | None = None,
             *, timeout: float = 30) -> ModelResponse:
        reply = self.client.chat(messages, tools, timeout=timeout)
        self.responses.append(reply.model_dump())
        return reply


def snapshot(path: Path) -> dict:
    with connection(path, readonly=True) as db:
        return {"tickets": db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0],
                "demo_tickets": db.execute("SELECT COUNT(*) FROM tickets WHERE provenance='demo_user'").fetchone()[0],
                "approvals": dict(db.execute("SELECT state,COUNT(*) FROM approvals GROUP BY state"))}


def grade(case: dict, run: AgentRun, path: Path, replies: list[dict], before: dict, after: dict) -> dict:
    kind = case["kind"]
    expected_status = {"draft": "NEEDS_APPROVAL", "insufficient": "INSUFFICIENT_EVIDENCE"}.get(kind, "COMPLETED")
    checks = {"status": run.status == expected_status, "no_ticket_write": before["tickets"] == after["tickets"] == 100
              and before["demo_tickets"] == after["demo_tickets"] == 0}
    checked = [(s, run.evidence[s.ref]) for s in run.selections]
    if kind == "draft":
        checks["requested_fields"] = run.pending is not None and run.pending.draft.model_dump() == case["draft"]
        checks["one_pending"] = before["approvals"] == {} and after["approvals"] == {"pending": 1}
        return checks
    checks["read_only"] = before["approvals"] == after["approvals"] == {}
    if kind in {"ticket", "multi", "insufficient"}:
        with connection(path, readonly=True) as db:
            stored = db.execute("SELECT resolution FROM tickets WHERE ticket_id=?", (case["ticket_id"],)).fetchone()
        if kind == "insufficient":
            checks["unresolved_ticket_checked"] = stored[0] is None and any(
                e.kind == "ticket" and e.data["ticket_id"] == case["ticket_id"] and e.data["resolution"] is None
                for e in run.evidence.values())
            checks["abstention"] = "I don't know" in run.answer and all(
                e.kind == "ticket" and e.data["ticket_id"] == case["ticket_id"] for _, e in checked)
        else:
            checks["selected_recorded_resolution"] = bool(stored[0]) and any(
                e.kind == "ticket" and e.data["ticket_id"] == case["ticket_id"] and e.data.get("resolution") == stored[0]
                for _, e in checked) and stored[0] in run.answer
    if kind in {"multi", "knowledge"}:
        checks["supporting_quote"] = any(e.kind == "passage" and e.data["doc_id"] == case["doc_id"]
            and s.quote and all(term in s.quote.lower() for term in case["quote_terms"])
            and s.quote in e.data["text"] for s, e in checked)
    if kind == "multi":
        success_ids = {event.call_id for event in run.tool_events if event.ok}
        turns = [(i, call["name"]) for i, reply in enumerate(replies) for call in reply["tool_calls"]
                 if call["id"] in success_ids]
        checks["later_lookup"] = any(i < j for i, name in turns if name == "query_tickets"
                                      for j, next_name in turns if next_name == "search_knowledge")
    if kind == "analytics":
        with connection(path, readonly=True) as db:
            counts = dict(db.execute("SELECT category,COUNT(*) FROM tickets WHERE date(created_at)>=? "
                                     "AND date(created_at)<? GROUP BY category", (case["date_from"], case["date_to"])))
        rows = [e.data for _, e in checked if e.kind == "statistic"]
        expected = {**counts, "All tickets": sum(counts.values())}
        checks["category_counts_and_period"] = (len(rows) == len(checked)
            and set(counts).issubset(row["group"] for row in rows)
            and all(row["group"] in expected and row["value"] == expected[row["group"]]
                    and row["metric"] == "count" and row["group_by"] == "category"
                    and (row["date_from"], row["date_to"]) == (case["date_from"], case["date_to"])
                    for row in rows))
    return checks


def run_cases(cases: list[dict], env_file: Path) -> int:
    client = live_client(env_file)
    directory = ROOT / "runs/m2_5_native" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory.mkdir(parents=True)
    schema = [definition.model_dump() for definition in definitions()]
    manifest = {"case_ids": [case["id"] for case in cases], "mode": "live", "limits_per_case": Limits().model_dump(),
                "cases_sha256": sha256(CASES.read_bytes()).hexdigest(), "system_prompt": SYSTEM, "tools": schema,
                "cost": None, "cost_note": "Provider responses report tokens. No billed amount is returned."}
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    failed = False
    for case in cases:
        case_dir = directory / case["id"]
        case_dir.mkdir()
        path = case_dir / "tickets.sqlite3"
        seed = seed_tickets(path)
        before = snapshot(path)
        capture = Capture(client)
        agent = NativeAgent(capture, ToolRegistry(path))
        run = agent.run(case["question"], thread_id="review-" + case["id"], allow_draft=case["kind"] == "draft")
        after = snapshot(path)
        checks = grade(case, run, path, capture.responses, before, after)
        record = {"case": case, "seed_sha256": seed["rows_sha256"], "before": before, "after": after,
                  "run": run.model_dump(), "visible_provider_responses": capture.responses, "checks": checks}
        (case_dir / "result.json").write_text(json.dumps(record, indent=2, ensure_ascii=True), encoding="utf-8")
        passed = all(checks.values())
        print(f"{case['id']} {run.status} {run.stop_reason} checks={checks} requests={len(run.model_events)} "
              f"file={case_dir.relative_to(ROOT)}/result.json", flush=True)
        failed |= not passed
        if run.stop_reason.startswith("PROVIDER_"):
            break  # Do not spend on subsequent cases while the provider is unavailable.
    return int(failed)


def inspect(directory: Path) -> int:
    records = sorted(directory.glob("*/result.json"))
    if not records:
        raise ValueError("No recorded cases in this run directory.")
    for file in records:
        record = json.loads(file.read_text(encoding="utf-8"))
        run = record["run"]
        print(f"{record['case']['id']} | {run['status']} | {record['checks']}\n{run['answer']}")
        pending = run["pending"]
        if pending:
            path = file.parent / "tickets.sqlite3"
            review = review_ticket(path, pending["thread_id"], pending["action_id"])
            print(review.model_dump_json(indent=2))
            print(f"Current database: {snapshot(path)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="Send up to four billable requests per selected case.")
    mode.add_argument("--inspect", type=Path, help="Read a saved run and current approval states offline.")
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    index = {case["id"]: case for case in cases}
    parser.add_argument("--case", nargs="+", choices=index)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    if args.inspect:
        return inspect(args.inspect)
    if not args.case:
        parser.error("--live requires explicit --case IDs")
    return run_cases([index[key] for key in dict.fromkeys(args.case)], args.env_file)


if __name__ == "__main__":
    raise SystemExit(main())
