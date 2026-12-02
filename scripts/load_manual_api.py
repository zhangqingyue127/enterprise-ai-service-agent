"""Exercise an ephemeral loopback Uvicorn server with a bounded HTTP workload."""

import json
import socket
from concurrent.futures import ThreadPoolExecutor
from threading import Thread
from time import monotonic, perf_counter, sleep
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import uvicorn

from enterprise_agent.rag.index import ROOT


def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config("enterprise_agent.api:app", log_level="error", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        try:
            deadline = monotonic() + 30
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(.05)
            with urlopen(url + "/health", timeout=5) as response:
                assert json.load(response)["manuals"] == 105
            invalid = Request(url + "/manuals/search", b'{"question":" "}', {"Content-Type": "application/json"})
            try:
                with urlopen(invalid, timeout=5):
                    raise AssertionError("Invalid lookup unexpectedly accepted")
            except HTTPError as exc:
                assert exc.code == 422
                exc.close()
            def run(i):
                q = ["git status --short", "git clone --bare", "git fetch --dry-run", "git log --reverse"][i % 4]
                start = perf_counter()
                req = Request(url + "/manuals/search", json.dumps({"question": q}).encode(),
                              {"Content-Type": "application/json"})
                with urlopen(req, timeout=15) as response:
                    data = json.load(response)
                    assert response.status == 200 and data["passages"] and data["provider_calls"] == 0
                return (perf_counter() - start) * 1000, data["cache"]
            start = perf_counter()
            with ThreadPoolExecutor(max_workers=8) as pool:
                rows = list(pool.map(run, range(40)))
            elapsed = perf_counter() - start
            receipt = dict(requests=len(rows), workers=8, distinct_queries=4, exact_hits=sum(h=="exact" for _,h in rows),
                           p95_ms=sorted(t for t,_ in rows)[37], requests_per_second=40/elapsed)
            dest = ROOT / "runs/m12/http.json"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
            print(receipt)
        finally:
            server.should_exit = True
            thread.join(timeout=15)


if __name__ == "__main__":
    main()
