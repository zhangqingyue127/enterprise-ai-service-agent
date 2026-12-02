"""Exercise offline service routes and compare them with independent disposable DB truth."""

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from enterprise_agent.agent.contracts import CreateTicketDraft, ToolError
from enterprise_agent.agent.fixed import run_fixed
from enterprise_agent.agent.tools import ToolRegistry
from enterprise_agent.agent.workflow import HumanEvent, open_workflow
from enterprise_agent.db.approval import decide_ticket
from enterprise_agent.db.seed import seed_tickets
from enterprise_agent.db.store import ROOT, connection
from scripts.evaluate_holdout import json_file


CASES = Path("evaluation/m5_service_regression.jsonl")
SOURCE_QUOTE = "you must authenticate with a personal access token instead of your password."


def state(db):
    with connection(db, readonly=True) as conn:
        return {"tickets": conn.execute("SELECT count(*) FROM tickets").fetchone()[0],
                "user_rows": [dict(r) for r in conn.execute("SELECT * FROM tickets WHERE provenance='demo_user'")],
                "approvals": dict(conn.execute("SELECT state,count(*) FROM approvals GROUP BY state"))}


def oracle(db, case):
    with connection(db, readonly=True) as conn:
        if case["kind"] == "form":
            return case["form"]
        if case["kind"] != "summary":
            row = conn.execute("SELECT * FROM tickets WHERE ticket_id=?", (case["ticket_id"],)).fetchone()
            ids = [r[0] for r in conn.execute("SELECT doc_id FROM ticket_documents WHERE ticket_id=? ORDER BY doc_id",
                                              (case["ticket_id"],))]
            return {**dict(row), "doc_ids": ids} if row else None
        groups = defaultdict(list)
        for row in conn.execute("SELECT created_at,resolved_at,category,status,priority FROM tickets"):
            if case["date_from"] <= row["created_at"][:10] < case["date_to"]:
                groups[row[case["group_by"]]].append(row)
    def aggregate(records):
        durations = [(datetime.fromisoformat(r["resolved_at"])-datetime.fromisoformat(r["created_at"])).total_seconds()
                     for r in records if r["resolved_at"]]
        n = len(records)
        if case["metric"] == "count":
            return dict(value=n, matched=n, denominator=n, missing=0)
        return dict(value=sum(durations)/(3600*len(durations)) if durations else None, matched=n,
                    denominator=len(durations), missing=n-len(durations))
    return {"groups": [dict(group=key, **aggregate(groups[key])) for key in sorted(groups)],
            "overall": aggregate([row for records in groups.values() for row in records])}


def form_run(db, strategy, case):
    form = CreateTicketDraft.model_validate(case["form"])
    if strategy == "fixed":
        result = ToolRegistry(db).execute("create_ticket_draft", form.model_dump(), thread_id="fixture", request_id="first")
        pending = result.data.model_dump()
    else:
        with open_workflow(db) as graph:
            view = graph.start("fixture", draft=form)
            if not view["interrupted"]:
                raise ValueError("Graph did not pause for review.")
            pending = view["run"]["pending"]
    preview = state(db)
    event = HumanEvent(thread_id="fixture", action_id=pending["action_id"], draft_hash=pending["draft_hash"],
                       decision=case["review_event"])
    if strategy == "fixed":
        def decide():
            return decide_ticket(db, **event.model_dump()).model_dump(mode="json")
    else:
        def decide():
            with open_workflow(db) as graph:
                return graph.resume(event)["receipt"]
    first = decide()
    replay = decide()
    return {"pending": pending, "before_fixture_event": preview, "receipt": first, "replay": replay}


def exercise(db, case, strategy, expected):
    if case["kind"] == "form":
        observed = form_run(db, strategy, case)
        approved = case["review_event"] == "approve"
        final = state(db)
        receipt = observed["receipt"]
        checks = {"pending_fields": observed["pending"]["draft"] == expected,
                  "preview_only": observed["before_fixture_event"] == dict(tickets=100,user_rows=[],approvals={"pending":1}),
                  "one_decision": final["approvals"] == {("committed" if approved else "rejected"):1},
                  "ticket_delta": final["tickets"] == 100+int(approved) and len(final["user_rows"]) == int(approved),
                  "receipt_state": receipt["state"] == ("committed" if approved else "rejected"),
                  "same_receipt": observed["replay"] == receipt}
        if approved:
            checks["reviewed_ticket"] = any(r["ticket_id"] == receipt["ticket_id"] and all(
                r[k] == expected[k] for k in ("title","description","category","priority")) for r in final["user_rows"])
        return observed, checks
    if strategy == "graph":
        with open_workflow(db) as graph:
            observed = graph.start("fixture", question=case["query"])["run"]
        records = [e["data"] for e in observed["evidence"].values() if e["kind"] == "ticket"]
        return observed, {"correct_status": observed["status"] == ("COMPLETED" if expected else "INSUFFICIENT_EVIDENCE"),
                          "independent_record": records == ([expected] if expected else []),
                          "tool_route": [e["name"] for e in observed["tool_events"]] == ["query_tickets"]}
    observed = run_fixed(case["query"], ToolRegistry(db))
    events = observed["events"]
    if case["kind"] == "summary":
        data = events[0]["result"]["data"] if events else {}
        return observed, {"complete": observed["status"] == "COMPLETED",
                          "route": [e["name"] for e in events] == ["analyze_tickets"],
                          "query_semantics": all(data.get(k) == case[k] for k in ("metric","group_by","date_from","date_to")),
                          "aggregates": all(data.get(k) == v for k,v in expected.items())}
    linked = case["kind"] == "multi" and bool(expected and expected["doc_ids"])
    complete = bool(expected and (case["kind"] != "multi" or linked))
    result = events[0]["result"] if events else {}
    record_matches = (result.get("data") or {}).get("rows") == [expected] if expected else result.get("error_code") == "NOT_FOUND"
    checks = {"status": observed["status"] == ("COMPLETED" if complete else "INSUFFICIENT_EVIDENCE"),
              "route": [e["name"] for e in events] == ["query_tickets"] + (["search_knowledge"] if linked else []),
              "independent_record": record_matches}
    if linked:
        passages = events[-1]["result"]["data"].get("passages", []) if events[-1]["result"]["ok"] else []
        checks["linked_support"] = any(p["doc_id"] in expected["doc_ids"] and SOURCE_QUOTE in p["text"] for p in passages)
    return observed, checks


def evaluate():
    from hashlib import sha256
    cases = list(map(json.loads,(ROOT/CASES).read_bytes().splitlines()))
    freeze = json.loads((ROOT/"evaluation/m5_service_freeze.json").read_bytes())
    for name, digest in freeze["sha256"].items():
        if sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest() != digest:
            raise ValueError(f"Frozen input changed: {name}")
    out = ROOT / "runs/m5_service" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True)
    json_file(out/"dataset_manifest.json", freeze)
    rows = []
    with (out/"raw_results.jsonl").open("x", encoding="utf-8") as stream:
        for case in cases:
            for strategy in ("fixed","graph","native"):
                with TemporaryDirectory() as tmp:
                    db = Path(tmp)/"tickets.sqlite3"
                    seed = seed_tickets(db)
                    if seed["rows_sha256"] != freeze["seed_rows_sha256"]:
                        raise ValueError("Unexpected seed snapshot.")
                    before = state(db)
                    expected = oracle(db, case)
                    row = dict(case_id=case["case_id"], strategy=strategy, query=case["query"], expected=expected,
                               before=before, checks={}, status="executed", provider_requests=0)
                    try:
                        if strategy == "native":
                            row.update(status="provider_not_run")
                        else:
                            observed, checks = exercise(db,case,strategy,expected)
                            row.update(observed=observed, checks=checks)
                    except ToolError as exc:
                        row.update(status="provider_not_run" if exc.code == "PROVIDER_REQUIRED" else "error",
                                   error=exc.code)
                    except Exception as exc:
                        row.update(status="error", error=f"{type(exc).__name__}: {exc}")
                    row["after"] = state(db)
                    if case["kind"] != "form" or row["status"] != "executed":
                        row["checks"]["no_side_effect"] = row["after"] == before
                    row["passed"] = all(row["checks"].values()) if row["status"] == "executed" else None
                    rows.append(row)
                    stream.write(json.dumps(row, ensure_ascii=False)+"\n")
                    stream.flush()
    summary = {s:dict(passed=sum(r["passed"] is True for r in rows if r["strategy"]==s),
                      executed=sum(r["status"]=="executed" for r in rows if r["strategy"]==s),
                      blocked=sum(r["status"]=="provider_not_run" for r in rows if r["strategy"]==s),
                      errors=sum(r["status"]=="error" for r in rows if r["strategy"]==s)) for s in ("fixed","graph","native")}
    json_file(out/"summary.json", summary)
    print(summary, out, flush=True)
    if any(r["passed"] is False or r["status"]=="error" or not all(r["checks"].values()) for r in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    evaluate()
