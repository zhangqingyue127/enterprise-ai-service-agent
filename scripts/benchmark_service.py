"""Measure the authenticated extractive HTTP route on an ephemeral loopback server."""

import hashlib
import json
import os
import secrets
import socket
import tempfile
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from threading import Thread
from time import monotonic, perf_counter, sleep, time
from urllib.request import Request, urlopen

import uvicorn


def benchmark():
    token = secrets.token_urlsafe(32)
    identity = dict(subject="benchmark", department="demo", role="support",
                    expires_at=int(time()) + 3600, token_sha256=hashlib.sha256(token.encode()).hexdigest())
    questions = ["git log --reverse", "git status --short", "git fetch --dry-run", "git clone --bare"]
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        os.environ.update(SERVICE_IDENTITIES=json.dumps([identity]), SERVICE_DATA_DIR=tmp, MANUAL_MODEL_MODE="lexical",
                          SERVICE_KNOWLEDGE_MODE="lexical")
        for name in ("SERVICE_POSTGRES_DSN", "SERVICE_REDIS_URL"):
            os.environ.pop(name, None)
        sock.bind(("127.0.0.1", 0))
        sock.listen(256)
        server = uvicorn.Server(uvicorn.Config("enterprise_agent.api:app", log_level="error", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            until = monotonic() + 45
            while thread.is_alive() and not server.started and monotonic() < until:
                sleep(.05)
            if not server.started:
                raise RuntimeError("Loopback server failed to start.")
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/api/v1/chat"
            headers = {"Content-Type": "application/json", "Authorization": "Bearer " + token}
            def one(i, mixed=False):
                check = lambda data: bool(data.get("citations"))
                if mixed and i % 10 == 0:
                    body = {"document": "bench", "content": f"Published benchmark revision {i}"}
                    req = Request(url.replace("/chat", "/documents"), json.dumps(body).encode(), headers)
                    check = lambda data: bool(data.get("task_id"))
                elif mixed and i % 3 == 0:
                    req = Request(url.replace("/chat", "/tickets?ticket_id=SYN-0001"), headers=headers)
                    check = lambda data: data.get("total_matched") == 1
                else:
                    req = Request(url, json.dumps({"question": questions[i % 4]}).encode(), headers)
                start = perf_counter()
                try:
                    with urlopen(req, timeout=15) as response:
                        ok = response.status in {200, 202} and check(json.load(response))
                except (OSError, ValueError):
                    ok = False
                return ok, (perf_counter() - start) * 1000
            for i in range(4):
                if not one(i)[0]:
                    raise RuntimeError("Warmup did not return cited evidence.")
            rows = []
            for workers, mixed in ((1, False), (10, False), (50, False), (100, False), (50, True)):
                count = max(40, workers * 2)
                start = perf_counter()
                with ThreadPoolExecutor(workers) as pool:
                    results = list(pool.map(lambda i: one(i, mixed), range(count)))
                elapsed = perf_counter() - start
                times = sorted(t for ok, t in results if ok)
                def percentile(p):
                    return round(times[ceil(len(times)*p)-1], 2) if times else None
                rows.append(dict(workload="mixed" if mixed else "chat", workers=workers, requests=count, errors=count-len(times), p50_ms=percentile(.50),
                                 p95_ms=percentile(.95), successful_rps=round(len(times)/elapsed, 2)))
            return rows
        finally:
            server.should_exit = True
            thread.join(20)


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
