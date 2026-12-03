"""Keep offline tests independent of developer credentials and network access."""

import socket
import sys

import pytest

from enterprise_agent.agent.tools import ToolRegistry
from enterprise_agent.db.store import connection, migrate


@pytest.fixture
def registry(tmp_path):
    path = tmp_path / "tools.sqlite3"
    with connection(path) as db, db:
        db.execute("BEGIN IMMEDIATE")
        migrate(db)
        db.execute("INSERT INTO seed_manifest VALUES(1,?)", ('{"as_of_date":"2026-11-27"}',))
        for key in ("a", "b"):
            db.execute("INSERT INTO documents VALUES(?,?,?,?)", (key, key, "https://docs.github.com/en/example", "v1"))
        for key, created, resolved in (
            ("early","2025-01-01T00:00:00Z", None),
            ("a","2026-10-29T00:00:00Z","2026-10-29T02:00:00Z"),
            ("b","2026-10-29T00:00:00Z",None),
            ("late","2026-11-28T00:00:00Z","2026-11-29T00:00:00Z"),
        ):
            db.execute("INSERT INTO tickets VALUES(?,?,?,?,?,?,?,?,?,?)", (
                key, "Review 100%_done" if key == "b" else "Review", "Support request", "ssh", "P2",
                "resolved" if resolved else "open", created, resolved, "Completed" if resolved else None, "synthetic"))
        db.execute("INSERT INTO ticket_documents VALUES('a','a')")
    return ToolRegistry(path)


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch, request):
    if request.node.get_closest_marker("live") or request.node.get_closest_marker("network"):
        return
    for field in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(field, raising=False)

    def deny_network(*args, **kwargs):
        pytest.fail("An offline test attempted network access.")

    connect = socket.socket.connect

    def offline_connect(sock, address):
        # Windows asyncio implements its internal wakeup pipe with the stdlib's
        # loopback socketpair. Keep application-initiated connections blocked.
        if (sys.platform == "win32" and address[0] in {"127.0.0.1", "::1"}
                and sys._getframe(1).f_code is getattr(socket.socketpair, "__code__", None)):
            return connect(sock, address)
        deny_network()

    monkeypatch.setattr(socket, "getaddrinfo", deny_network)
    monkeypatch.setattr(socket.socket, "connect", offline_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", deny_network)
