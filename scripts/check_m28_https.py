"""Probe the running M28 HTTPS endpoint with an explicitly trusted local certificate."""

import argparse
import hashlib
import subprocess
from uuid import uuid4
import json
import ssl
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--restart-check", action="store_true", help="Restart the deployed API and verify a synthetic document.")
    args = parser.parse_args()
    context = ssl.create_default_context(cafile=str(args.state / "cert.pem"))
    client = build_opener(ProxyHandler({}), HTTPSHandler(context=context))
    base = "https://127.0.0.1:18743"
    def fetch(path, expected, token=None, body=None, method=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        request = Request(base + path, None if body is None else json.dumps(body).encode(), headers, method=method)
        for attempt in range(10):
            try:
                response = client.open(request, timeout=5)
            except HTTPError as exc:
                response = exc
            except URLError:
                if attempt == 9:
                    raise
                time.sleep(.3)
                continue
            with response:
                if response.status != expected:
                    raise RuntimeError(f"{path}: expected {expected}, received {response.status}")
                return json.load(response) if expected in (200, 202) else None
    token = (args.state / "support.token").read_text().strip()
    path = "/api/v1/tickets?ticket_id=SYN-0001"
    fetch(path, 401)
    fetch("/docs", 404)
    ticket = fetch(path, 200, token)
    if ticket["total_matched"] != 1 or ticket["rows"][0]["ticket_id"] != "SYN-0001":
        raise RuntimeError("Unexpected ticket response.")
    answer = fetch("/api/v1/chat", 200, token, {"question":"git status --short"})
    if not answer["citations"]:
        raise RuntimeError("Expected a cited manual excerpt.")
    print("HTTPS verified: anonymous 401; docs 404; authorized ticket and cited chat 200.")

    if args.restart_check:
        def wait_task(job):
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                result = fetch("/api/v1/tasks/" + job["task_id"], 200, token)
                if result["state"] == "completed":
                    return result["revision"]
                if result["state"] == "failed":
                    raise RuntimeError(result["error"])
                time.sleep(.2)
            raise TimeoutError("Timed out waiting for document publication.")

        label = "probe" + uuid4().hex
        text = f"The {label} retry delay is 28 seconds."
        job = fetch("/api/v1/documents", 202, token, {"document": label, "content": text})
        digest = wait_task(job)
        if digest != hashlib.sha256(text.encode()).hexdigest():
            raise RuntimeError("Unexpected published revision.")
        try:
            old = subprocess.check_output(["systemctl", "--user", "show", "enterprise-agent-m28-api",
                                           "-p", "InvocationID", "--value"]).strip()
            subprocess.run(["systemctl", "--user", "restart", "enterprise-agent-m28-api"], check=True)
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                try:
                    with client.open(Request(base + path, headers={"Authorization": "Bearer " + token}), timeout=3):
                        break
                except (URLError, TimeoutError):
                    time.sleep(.5)
            else:
                raise TimeoutError("API did not recover behind the proxy.")
            new = subprocess.check_output(["systemctl", "--user", "show", "enterprise-agent-m28-api",
                                           "-p", "InvocationID", "--value"]).strip()
            result = fetch("/api/v1/chat", 200, token, {"question": label, "collection": "department"})
            if not old or new == old or result["answer"] != text or result["citations"][0]["revision"] != digest:
                raise RuntimeError("Restart persistence check failed.")
            print("API restart verified: new invocation, same answer and document revision through HTTPS.")
        finally:
            wait_task(fetch("/api/v1/documents/" + label, 202, token, method="DELETE"))


if __name__ == "__main__":
    main()
