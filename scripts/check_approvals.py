"""Measure local approval outcomes across fresh CLI processes using a disposable seed."""

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from enterprise_agent.db.store import ROOT, connection


def cli(path: Path, *arguments: str, stdin: dict | None = None, expected_code: int = 0) -> dict:
    completed = subprocess.run([sys.executable, "-m", "enterprise_agent.cli", *arguments, "--db", str(path)],
                               cwd=ROOT, input=json.dumps(stdin) if stdin is not None else "",
                               capture_output=True, text=True, timeout=30)
    if completed.returncode != expected_code:
        raise RuntimeError(f"CLI exited {completed.returncode}: {completed.stderr or completed.stdout}")
    return json.loads(completed.stdout or completed.stderr)


def counts(path: Path) -> dict:
    with connection(path, readonly=True) as db:
        return {"tickets": db.execute("SELECT count(*) FROM tickets").fetchone()[0],
                "demo_tickets": db.execute("SELECT count(*) FROM tickets WHERE provenance='demo_user'").fetchone()[0],
                "approval_states": dict(db.execute("SELECT state,count(*) FROM approvals GROUP BY state"))}


def main() -> int:
    with TemporaryDirectory() as temporary:
        path = Path(temporary) / "tickets.sqlite3"
        cli(path, "seed-tickets")
        baseline = counts(path)
        draft = {"title": "Review repository access", "description": "Please check my access to the training repo.",
                 "category": "access", "priority": "P3", "doc_ids": ["ghdocs-about-ssh"]}
        def prepare(request_id: str) -> list[str]:
            result = cli(path, "tool", "create_ticket_draft", "--thread-id", "training", "--request-id", request_id, stdin=draft)
            return ["review-ticket", "--thread-id", "training", "--action-id", result["data"]["action_id"]]
        first = prepare("first")
        preview = cli(path, *first)
        after_preview = counts(path)
        stale = cli(path, *first, "--decision", "approve", "--draft-hash", "0" * 64, expected_code=1)
        wrong_thread = cli(path, "review-ticket", "--thread-id", "other", "--action-id", preview["action_id"],
                           "--decision", "approve", "--draft-hash", preview["draft_hash"], expected_code=1)
        after_blocked = counts(path)
        confirm = [*first, "--decision", "approve", "--draft-hash", preview["draft_hash"]]
        committed = cli(path, *confirm)
        after_approval = counts(path)
        replay = cli(path, *confirm)
        after_replay = counts(path)
        second = prepare("second")
        other = cli(path, *second)
        rejected = cli(path, *second, "--decision", "reject", "--draft-hash", other["draft_hash"])
        conflict = cli(path, *second, "--decision", "approve", "--draft-hash", other["draft_hash"], expected_code=1)
        record = cli(path, "tool", "query_tickets", stdin={"ticket_id": committed["ticket_id"]})["data"]["rows"][0]
        final = counts(path)
        with connection(path, readonly=True) as db:
            foreign_key_errors = [list(row) for row in db.execute("PRAGMA foreign_key_check")]
        checks = {
            "preview_only": after_preview == {"tickets": 100, "demo_tickets": 0, "approval_states": {"pending": 1}},
            "invalid_decisions_preserve_state": after_blocked == after_preview
                and (stale["error_code"], wrong_thread["error_code"]) == ("STALE_DRAFT", "ACTION_NOT_FOUND"),
            "one_commit": committed["state"] == "committed" and after_approval["tickets"] == baseline["tickets"] + 1,
            "restart_replay": replay == committed and after_replay == after_approval,
            "rejection_is_terminal": rejected["state"] == "rejected" and conflict["error_code"] == "DECISION_CONFLICT"
                and final == {"tickets": 101, "demo_tickets": 1, "approval_states": {"committed": 1, "rejected": 1}},
            "stored_ticket_matches_reviewed_fields": all(record[key] == value for key, value in draft.items())
                and record["provenance"] == "demo_user" and record["status"] == "open",
            "valid_links": not foreign_key_errors,
        }
    report = {"mode": "simulated_user_cli_events_disposable_sqlite", "provider_requests": 0, "checks": checks,
              "baseline": baseline, "after_preview": after_preview, "after_blocked": after_blocked,
              "after_approval": after_approval, "after_replay": after_replay, "final": final,
              "preview": preview, "commit": committed, "replay": replay, "reject": rejected,
              "blocked": [stale, wrong_thread, conflict], "stored_ticket": record}
    directory = ROOT / "runs/m2_4_approvals" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory.mkdir(parents=True)
    (directory / "results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Checks: {checks}\nFinal: {final}\nTrace: {directory.relative_to(ROOT)}")
    return int(not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
