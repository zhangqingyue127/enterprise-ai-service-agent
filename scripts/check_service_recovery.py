"""Verify two loopback server processes, restart persistence and a temporary database fault."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from time import monotonic, sleep, time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def call(url, token, body=None):
    req = Request(url, json.dumps(body).encode() if body is not None else None,
                  {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=5) as response:
            return response.status, json.load(response)
    except HTTPError as exc:
        with exc:
            return exc.code, json.load(exc)


@contextmanager
def serve(env, token):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    command = [sys.executable, "-m", "uvicorn", "enterprise_agent.api:app", "--host", "127.0.0.1",
               "--port", str(port), "--log-level", "error", "--no-access-log"]
    process = subprocess.Popen(command, env=env)
    try:
        end = monotonic() + 45
        while monotonic() < end and process.poll() is None:
            try:
                if call(base + "/ready", token)[0] == 200:
                    break
            except URLError:
                pass
            sleep(.1)
        else:
            raise RuntimeError("Service startup failed.")
        yield base
    finally:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def main():
    token = secrets.token_urlsafe(32)
    actor = dict(subject="recovery", department="ops", role="support", expires_at=int(time()) + 3600,
                 token_sha256=hashlib.sha256(token.encode()).hexdigest())
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, SERVICE_IDENTITIES=json.dumps([actor]), SERVICE_DATA_DIR=tmp,
                   SERVICE_ALLOW_PROVIDER="0", MANUAL_MODEL_MODE="lexical", SERVICE_KNOWLEDGE_MODE="lexical")
        for key in ("SERVICE_POSTGRES_DSN", "SERVICE_REDIS_URL"):
            env.pop(key, None)
        with serve(env, token) as first:
            with serve(env, token) as second:
                status, draft = call(first + "/api/v1/tickets/drafts", token, {"thread_id":"one", "request_id":"draft",
                    "draft":{"title":"Check service", "description":"Recovery exercise", "category":"git","priority":"P3"}})
                assert status == 200
                decision = {"owner":"recovery", "decision":"approve", **{k:draft[k] for k in ("action_id","thread_id","draft_hash")}}
                status, committed = call(second + "/api/v1/approvals", token, decision)
                assert status == 200
            with serve(env, token) as restarted:
                status, again = call(restarted + "/api/v1/approvals", token, decision)
                assert status == 200 and again["ticket_id"] == committed["ticket_id"]
                database = Path(tmp) / "ops/recovery/tickets.sqlite3"
                unavailable = database.with_suffix(".unavailable")
                database.rename(unavailable)
                try:
                    assert call(restarted + "/api/v1/tickets", token)[0] == 503
                    assert call(restarted + "/ready", token)[0] == 503
                finally:
                    unavailable.rename(database)
                assert call(restarted + "/api/v1/tickets?ticket_id=" + again["ticket_id"], token)[0] == 200
                assert call(restarted + "/api/v1/agent/run", token, {"question":"Help", "mode":"native"})[0] == 503
    print("Verified cross-process approval, process restart, database fault/recovery and provider-disabled response.")


if __name__ == "__main__":
    main()
