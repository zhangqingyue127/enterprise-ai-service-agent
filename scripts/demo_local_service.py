"""Guided service desk demo using a temporary SQLite workspace and real loopback HTTP."""

import hashlib
import json
import os
import secrets
import sys
import tempfile
from time import monotonic, sleep, time
from urllib.parse import urlencode

from check_service_recovery import call, serve


def request(base, token, path, body=None, expected=200):
    status, result = call(base + "/api/v1" + path, token, body)
    if status != expected:
        raise RuntimeError(f"{path} returned HTTP {status}: {result}")
    return result


def wait_for_revision(base, support, task):
    deadline = monotonic() + 20
    while monotonic() < deadline:
        result = request(base, support, "/tasks/" + task)
        if result["state"] == "completed":
            return result["revision"]
        if result["state"] == "failed":
            raise RuntimeError(result["error"])
        sleep(.1)
    raise TimeoutError(f"Document task {task} exceeded 20 seconds.")


def demonstrate_knowledge(base, employee, support):
    print("\nDepartment knowledge")
    document = "gateway-guide"
    question = {"collection": "department", "question": "What is the gateway retry delay?"}
    first = "The gateway retry delay is 30 seconds."
    second = "The gateway retry delay is 45 seconds."
    original = hashlib.sha256(first.encode()).hexdigest()
    for stage, content in (("Publish", first), ("Update", second), ("Restore", first)):
        if stage == "Restore":
            job = request(base, support, f"/documents/{document}/restore/{original}", {}, expected=202)
        else:
            job = request(base, support, "/documents", {"document": document, "content": content}, expected=202)
        revision = wait_for_revision(base, support, job["task_id"])
        result = request(base, employee, "/chat", question)
        if (revision != hashlib.sha256(content.encode()).hexdigest() or result["answer"] != content
                or not result["citations"] or any(c["revision"] != revision or c["doc_id"] != document
                                                  for c in result["citations"])):
            raise RuntimeError("The answer or citation does not match the published revision.")
        print(f"  {stage:7} {result['answer']}  [{document} @ {revision[:12]}]")


def demonstrate_review(base, employee, support):
    print("\nTicket review")
    payload = {"title": "Gateway retry timing", "description": "Please confirm the documented retry delay.",
               "category": "other", "priority": "P3"}
    draft = request(base, employee, "/tickets/drafts", {"thread_id": "walkthrough", "request_id": "first", "draft": payload})
    query = urlencode({"owner": "employee", "thread_id": draft["thread_id"]})
    review = request(base, support, f"/approvals/{draft['action_id']}?{query}")
    if review["state"] != "pending" or review["draft_hash"] != draft["draft_hash"]:
        raise RuntimeError("Unexpected draft state or version.")
    print(json.dumps(review["draft"], indent=2))
    print(f"  Pending action {review['action_id']}. Expires at {review['expires_at']}.")
    if not sys.stdin.isatty():
        print("  No interactive reviewer present. Draft left pending.")
        return
    try:
        decision = input("  Type approve or reject, or press Enter to leave pending: ").strip().lower()
    except EOFError:
        decision = ""
    if decision not in {"approve", "reject"}:
        print("  Draft left pending.")
        return
    action = {key: review[key] for key in ("thread_id", "action_id", "draft_hash")}
    result = request(base, support, "/approvals", dict(action, owner="employee", decision=decision))
    print(f"  Review outcome: {result['state']}")
    if decision == "approve":
        ticket_id = result["ticket_id"]
        records = request(base, employee, "/tickets?" + urlencode({"ticket_id":ticket_id}))
        if records["total_matched"] != 1 or records["rows"][0]["title"] != payload["title"]:
            raise RuntimeError("The committed ticket could not be verified.")
        print(f"  Employee retrieved {ticket_id}: {records['rows'][0]['title']}")


def main():
    accounts = []
    tokens = {}
    for subject, role in (("employee", "employee"), ("reviewer", "support")):
        token = secrets.token_urlsafe(32)
        tokens[subject] = token
        accounts.append(dict(subject=subject, department="support", role=role,
                             token_sha256=hashlib.sha256(token.encode()).hexdigest(), expires_at=int(time())+3600))
    with tempfile.TemporaryDirectory(prefix="service-demo-") as directory:
        env = dict(os.environ, SERVICE_IDENTITIES=json.dumps(accounts), SERVICE_DATA_DIR=directory,
                   MANUAL_MODEL_MODE="lexical", SERVICE_KNOWLEDGE_MODE="lexical", SERVICE_ALLOW_PROVIDER="0")
        for name in ("SERVICE_POSTGRES_DSN", "SERVICE_REDIS_URL"):
            env.pop(name, None)
        with serve(env, tokens["employee"]) as base:
            print(f"Local service desk demo at {base}. This session uses temporary synthetic data.")
            demonstrate_knowledge(base, tokens["employee"], tokens["reviewer"])
            demonstrate_review(base, tokens["employee"], tokens["reviewer"])
    print("Demo finished. The server stopped and the temporary workspace was removed.")


if __name__ == "__main__":
    main()
