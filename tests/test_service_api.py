"""Exercise HTTP ownership, reviews, durable imports and extractive answers offline."""

from dataclasses import asdict
import hashlib
import os
import shutil
import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from enterprise_agent.api import app
from enterprise_agent.db.store import ROOT
from enterprise_agent.rag.loader import load_fixtures

if os.getenv("SERVICE_SMOKE") == "1":
    pytestmark = pytest.mark.network


@pytest.fixture
def service(tmp_path, monkeypatch, registry):
    if os.getenv("SERVICE_SMOKE") != "1":
        monkeypatch.delenv("SERVICE_POSTGRES_DSN", raising=False)
        monkeypatch.delenv("SERVICE_REDIS_URL", raising=False)
    if os.getenv("SERVICE_SMOKE") != "1" or os.getenv("SERVICE_FIXTURE_CORPUS") == "1":
        docs = {d.doc_id: asdict(d) for d in load_fixtures(ROOT / "data/fixtures")}
        monkeypatch.setattr("enterprise_agent.rag.efficient.checked_docs", lambda: docs)
        def seed_fixture(path):
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                shutil.copyfile(registry.db_path, path)
                import sqlite3
                with sqlite3.connect(path) as db:
                    db.execute("UPDATE tickets SET ticket_id='SYN-0001' WHERE ticket_id='early'")
        monkeypatch.setattr("enterprise_agent.service_api.seed_tickets", seed_fixture)
    accounts = (("alice", "ops", "employee"), ("bob", "ops", "support"), ("eve", "sales", "support"))
    config = [dict(subject=s, department=d, role=r, expires_at=int(time.time()) + 600,
                   token_sha256=hashlib.sha256(s.encode()).hexdigest()) for s, d, r in accounts]
    monkeypatch.setenv("SERVICE_IDENTITIES", json.dumps(config))
    monkeypatch.setenv("SERVICE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MANUAL_MODEL_MODE", "lexical")
    with TestClient(app) as client:
        yield client


def auth(subject):
    return {"Authorization": "Bearer " + subject}


def test_ticket_lifecycle(service):
    path = "/api/v1/tickets"
    assert service.get(path).status_code == 401
    assert service.post("/manuals/search", json={"question":"Git?"}).status_code == 401
    assert service.get("/ready").status_code == 200
    response = service.get(path, params={"ticket_id": "SYN-0001"}, headers=auth("alice"))
    assert response.json()["total_matched"] == 1
    assert response.headers["x-request-id"]
    draft = service.post(path + "/drafts", headers=auth("alice"), json={
        "request_id": "first", "thread_id": "t1", "draft": {
            "category": "git", "priority": "P3", "title": "Need help", "description": "Review a merge."}
    }).json()
    decision = {"owner": "alice", "thread_id": "t1", "action_id": draft["action_id"],
                "draft_hash": draft["draft_hash"], "decision": "approve"}
    for subject, status in (("alice", 403), ("eve", 404)):
        assert service.post("/api/v1/approvals", json=decision, headers=auth(subject)).status_code == status
    def confirm(_):
        return service.post("/api/v1/approvals", json=decision, headers=auth("bob")).json()["ticket_id"]
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(confirm, range(2))
    assert a == b
    recent = service.get(path, headers=auth("alice")).json()
    assert a in {row["ticket_id"] for row in recent["rows"]}
    assert service.get(path, params={"ticket_id": a}, headers=auth("alice")).status_code == 200
    assert service.get(path, params={"ticket_id": a}, headers=auth("bob")).status_code == 404
    result = service.post("/api/v1/agent/run", headers=auth("alice"), json={"question": "Show ticket SYN-0001"})
    assert result.json()["status"] == "COMPLETED"


def test_index_update_and_department_boundary(service):
    def publish(content):
        url = "/api/v1/documents"
        if content is None:
            job = service.delete(url + "/handbook", headers=auth("bob"))
        else:
            job = service.post(url, json={"document": "handbook", "content": content}, headers=auth("bob"))
        assert job.status_code == 202
        url = "/api/v1/tasks/" + job.json()["task_id"]
        assert service.get(url, headers=auth("eve")).status_code == 404
        for _ in range(100):
            status = service.get(url, headers=auth("bob")).json()
            if status["state"] == "completed":
                return status["revision"]
            time.sleep(.02)
        pytest.fail("Import timed out.")

    def ask(subject, word):
        return service.post("/api/v1/chat", headers=auth(subject),
                            json={"collection": "department", "question": word}).json()["answer"]

    first = publish("albatross")
    assert first == publish("albatross")
    assert ask("alice", "albatross") == "albatross"
    assert ask("eve", "albatross") is None
    publish("flamingo")
    assert ask("alice", "albatross") is None
    assert ask("alice", "flamingo") == "flamingo"
    publish(None)
    assert ask("alice", "flamingo") is None

    restored = service.post("/api/v1/documents/handbook/restore/" + first, headers=auth("bob"))
    assert restored.status_code == 202
    for _ in range(100):
        if ask("alice", "albatross") == "albatross":
            break
        time.sleep(.02)
    else:
        pytest.fail("Restored revision was not published.")


def test_provider_gate_and_cache(service, monkeypatch):
    monkeypatch.delenv("SERVICE_ALLOW_PROVIDER", raising=False)
    native = service.post("/api/v1/agent/run", headers=auth("alice"), json={"mode": "native", "question": "Help"})
    assert native.status_code == 503
    query = {"question": "git status --short"}
    for _ in range(2):
        assert service.post("/api/v1/chat", headers=auth("alice"), json=query).status_code == 200
    if os.getenv("SERVICE_SMOKE") == "1":
        cache = app.state.cache
        hits, outcome = cache.search(app.state.private_manuals["alice"], query["question"], "ops/alice")
        assert outcome == "shared_hit"
        _, other = cache.search(app.state.private_manuals["bob"], query["question"], "ops/bob")
        assert other == "shared_miss"


def test_metrics_only_credential(service, monkeypatch):
    token = "test-metrics-read"
    monkeypatch.setenv("SERVICE_METRICS_SHA256", hashlib.sha256(token.encode()).hexdigest())
    assert service.get("/metrics", headers=auth("alice")).status_code == 403
    assert "service_requests_total" in service.get("/metrics", headers=auth(token)).text
    assert service.get("/api/v1/tickets", headers=auth(token)).status_code == 401
