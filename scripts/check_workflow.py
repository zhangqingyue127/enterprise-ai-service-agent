"""Exercise actual process restarts against disposable SQLite files with simulated user decisions."""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from enterprise_agent.db.seed import seed_tickets
from enterprise_agent.db.store import ROOT, connection


def counts(path: Path) -> dict:
    with connection(path, readonly=True) as db:
        return {"tickets": db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0],
                "states": dict(db.execute("SELECT state,COUNT(*) FROM approvals GROUP BY state"))}


def replay(source: Path) -> dict:
    from enterprise_agent.agent.workflow import open_workflow
    from enterprise_agent.llm import FakeLLM, ModelResponse

    raw = source.read_bytes()
    original = json.loads(raw)
    if original["case"]["kind"] != "multi" or original["run"]["status"] != "COMPLETED":
        raise ValueError("Choose a completed M2.5 multi-tool record.")
    responses = [ModelResponse.model_validate_json(json.dumps(r)) for r in original["visible_provider_responses"]]
    with TemporaryDirectory() as directory:
        path = Path(directory) / "replay.sqlite3"
        seed_tickets(path)
        with open_workflow(path, client=FakeLLM(responses)) as graph:
            result = graph.start("multi-replay", question=original["case"]["question"])
        final = counts(path)
    steps = [(e["name"], e["ok"]) for e in result["run"]["tool_events"]]
    checks = {"same_answer": result["run"]["status"] == "COMPLETED" and result["run"]["answer"] == original["run"]["answer"],
              "real_ticket_and_knowledge_tools": steps == [("query_tickets", True), ("search_knowledge", True)],
              "graph_routing": result["nodes"] == ["start", "model", "tools", "model", "tools", "model"],
              "read_only": final == {"tickets": 100, "states": {}}}
    return {"mode": "recorded_provider_responses_real_local_tools", "provider_requests": 0,
            "source_sha256": sha256(raw).hexdigest(), "checks": checks, "final": final, "workflow": result}


def crash_check() -> dict:
    with TemporaryDirectory() as directory:
        path = Path(directory) / "demo.sqlite3"
        seed_tickets(path)
        events = []

        def cli(operation, thread, *options, data=None, error=None):
            command = [sys.executable, "-m", "enterprise_agent.cli", "workflow", operation, "--db", str(path),
                       "--thread-id", thread, *options]
            child = subprocess.run(command, input=json.dumps(data) if data else "", capture_output=True,
                                   text=True, cwd=ROOT, timeout=60)
            if error:
                assert child.returncode == 1 and error in child.stderr, child.stderr
                events.append({"operation": operation, "thread": thread, "error": error, "database": counts(path)})
                return
            assert child.returncode == 0, child.stderr
            view = json.loads(child.stdout)
            events.append({"operation": operation, "thread": thread, "state": view, "database": counts(path)})
            return view

        baseline = counts(path)
        lookup = cli("ask", "read", "--question", "Show ticket SYN-0003")
        draft = {"title": "Training access", "description": "Check training repository access.",
                 "priority": "P3", "category": "access", "doc_ids": ["ghdocs-about-ssh"]}
        accept = cli("draft", "approve-demo", data=draft)["run"]["pending"]
        decline = cli("draft", "reject-demo", data=draft)["run"]["pending"]
        recovered = cli("recover", "approve-demo")
        def fields(p, choice):
            return ["--action-id", p["action_id"], "--draft-hash", p["draft_hash"], "--decision", choice]
        cli("decide", "reject-demo", *fields(accept, "approve"), error="DECISION_MISMATCH")
        cli("decide", "approve-demo", *fields({**accept, "draft_hash": "0"*64}, "approve"), error="DECISION_MISMATCH")
        before = counts(path)
        # Kill the worker immediately after SQLite commits, before LangGraph can checkpoint the node result.
        crash = """import json,os,sys
from pathlib import Path
from enterprise_agent.agent import workflow
original = workflow.decide_ticket
def stop_after_commit(*args):
    original(*args)
    os._exit(71)
workflow.decide_ticket = stop_after_commit
with workflow.open_workflow(Path(sys.argv[1])) as graph:
    graph.resume(workflow.HumanEvent.model_validate_json(sys.argv[2]))
"""
        decision = {k: accept[k] for k in ("thread_id", "action_id", "draft_hash")}
        decision["decision"] = "approve"
        child = subprocess.run([sys.executable, "-c", crash, str(path), json.dumps(decision)],
                               capture_output=True, text=True, cwd=ROOT, timeout=60)
        assert child.returncode == 71, child.stderr
        after_crash = counts(path)
        interrupted = cli("inspect", "approve-demo")
        committed = cli("recover", "approve-demo")
        repeated = cli("decide", "approve-demo", *fields(accept, "approve"))
        rejected = cli("decide", "reject-demo", *fields(decline, "reject"))
        final = counts(path)
        with connection(path, readonly=True) as db:
            assert not list(db.execute("PRAGMA foreign_key_check"))
            rows = db.execute("SELECT t.ticket_id,t.provenance,td.doc_id FROM tickets t JOIN ticket_documents td "
                              "ON t.ticket_id=td.ticket_id WHERE t.provenance='demo_user'").fetchall()
        checks = {
            "offline_exact_lookup": lookup["run"]["stop_reason"] == "TICKET_LOOKUP" and not lookup["run"]["model_events"],
            "paused_after_restart": recovered["interrupted"] and recovered["run"]["pending"] == accept,
            "wrong_thread_and_hash_no_insert": before == {"tickets": 100, "states": {"pending": 2}},
            "killed_after_durable_commit": child.returncode == 71 and after_crash["tickets"] == 101
                                          and interrupted["next"] == ["decision"] and not interrupted["receipt"],
            "checkpoint_recovery_and_replay": committed["receipt"] == repeated["receipt"]
                                               and committed["run"]["status"] == "COMPLETED",
            "exact_written_ticket": [tuple(row) for row in rows] ==
                                    [(committed["receipt"]["ticket_id"], "demo_user", "ghdocs-about-ssh")],
            "cancellation": rejected["run"]["status"] == "REJECTED" and rejected["receipt"]["ticket_id"] is None,
            "final_counts": final == {"tickets": 101, "states": {"committed": 1, "rejected": 1}},
        }
    return {"mode": "offline_simulated_decisions_real_processes", "provider_requests": 0,
            "crash_exit_code": child.returncode, "baseline": baseline, "after_crash": after_crash,
            "final": final, "checks": checks, "events": events}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, help="Replay a saved M2.5 multi-tool case with the local index.")
    args = parser.parse_args()
    report = replay(args.replay) if args.replay else crash_check()
    output = ROOT / "runs/m3_workflow" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output.mkdir(parents=True)
    (output / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{report['checks']}\nFinal: {report['final']}\nTrace: {output.relative_to(ROOT)}")
    return int(not all(report["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
