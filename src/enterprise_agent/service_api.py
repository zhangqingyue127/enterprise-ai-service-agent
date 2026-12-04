"""Versioned HTTP surface for the local and single-server service."""

import asyncio
import json
import logging
import os
import sqlite3
import threading
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from time import perf_counter
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import StringConstraints

from enterprise_agent.agent.contracts import CreateTicketDraft, ID, QueryTickets, ToolError
from enterprise_agent.agent.fixed import run_fixed
from enterprise_agent.agent.tools import ToolRegistry
from enterprise_agent.db.approval import Decision, decide_ticket, review_ticket
from enterprise_agent.db.repository import prepare_ticket, query_tickets
from enterprise_agent.db.postgres import PostgresTickets
from enterprise_agent.db.seed import seed_tickets
from enterprise_agent.db.store import ROOT, connection
from enterprise_agent.knowledge_store import KnowledgeStore
from enterprise_agent.llm import Contract
from enterprise_agent.rag.adaptive import qualifies
from enterprise_agent.rag.interactive_qa import InteractiveQA
from enterprise_agent.service_metrics import HttpMetrics
from enterprise_agent.shared_cache import SharedManualCache
from enterprise_agent.service_auth import AccessTokens, Actor, Digest, Name, identities, monitor, require_support


router = APIRouter(prefix="/api/v1")
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64000)]
log = logging.getLogger("uvicorn.error")


class Chat(Contract):
    question: Question
    collection: Literal["manuals", "department", "github_docs"] = "manuals"
    stream: bool = False
    generate: bool = False


class AgentRequest(Contract):
    question: Question
    mode: Literal["fixed", "native"] = "fixed"
    allow_draft: bool = False
    thread_id: ID | None = None


class Document(Contract):
    document: Name
    content: Content


class Draft(Contract):
    request_id: ID
    thread_id: ID
    draft: CreateTicketDraft


class Approval(Contract):
    owner: Name
    action_id: ID
    thread_id: ID
    draft_hash: Digest
    decision: Decision


@asynccontextmanager
async def service_lifespan(app):
    app.state.metrics = HttpMetrics()
    app.state.qa = InteractiveQA(strategy="hybrid_rrf")
    app.state.identities = identities()
    app.state.oidc = AccessTokens() if any(x.oidc_sub for x in app.state.identities) else None
    root = Path(os.environ.get("SERVICE_DATA_DIR", ROOT / "data/runtime/service"))
    app.state.knowledge = None
    app.state.cache = None
    if app.state.identities and os.getenv("SERVICE_REDIS_URL"):
        app.state.cache = SharedManualCache(os.environ["SERVICE_REDIS_URL"], os.getenv("MANUAL_MODEL_MODE", "lexical"))
    app.state.provider_slots = threading.BoundedSemaphore(2)
    stop = threading.Event()
    pool = None
    app.state.pg_pool = None
    app.state.tickets = {}
    app.state.private_manuals = {a.subject: app.state.manuals.isolated_cache() for a in app.state.identities}
    if app.state.identities and os.getenv("SERVICE_POSTGRES_DSN"):
        from psycopg_pool import ConnectionPool
        pool = ConnectionPool(os.environ["SERVICE_POSTGRES_DSN"], min_size=0, max_size=8, timeout=5, open=True)
    app.state.pg_pool = pool
    try:
        if app.state.identities:
            for actor in app.state.identities:
                path = root / actor.department / actor.subject / "tickets.sqlite3"
                seed_tickets(path)
                target = path
                if pool:
                    target = PostgresTickets.for_owner(pool, actor.department, actor.subject)
                    target.initialize(path)
                app.state.tickets[actor.subject] = target
            encoder = None
            if os.getenv("SERVICE_KNOWLEDGE_MODE", "lexical") == "hybrid":
                from enterprise_agent.rag.embeddings import BGEEncoder, MODEL_DIR
                encoder = BGEEncoder(ROOT / MODEL_DIR)
            elif os.getenv("SERVICE_KNOWLEDGE_MODE", "lexical") != "lexical":
                raise ValueError("SERVICE_KNOWLEDGE_MODE must be lexical or hybrid.")
            app.state.knowledge = KnowledgeStore((root / "knowledge.sqlite3").resolve(), encoder)
    except BaseException:
        if pool:
            pool.close()
        if app.state.cache:
            app.state.cache.client.close()
        raise

    def work():
        while not stop.is_set():
            try:
                if app.state.knowledge.advance():
                    continue
            except sqlite3.Error as exc:
                log.error("document_worker database_error=%s", exc.sqlite_errorname)
            stop.wait(0.2)

    worker = asyncio.create_task(asyncio.to_thread(work)) if app.state.knowledge else None
    app.state.worker = worker
    try:
        yield
    finally:
        stop.set()
        if worker:
            await worker
        if pool:
            pool.close()
        if app.state.cache:
            app.state.cache.client.close()


def ticket_path(request, actor, owner=None):
    request.state.component = "ticket_store"
    owner = owner or actor.subject
    if owner != actor.subject:
        require_support(actor)
        if not any(x.subject == owner and x.department == actor.department for x in request.app.state.identities):
            raise HTTPException(404, "Unknown owner.")
    return request.app.state.tickets[owner]


@router.post("/chat")
def chat(body: Chat, request: Request, actor: Actor):
    request.state.component = "retrieval." + body.collection
    if body.collection == "github_docs":
        service = request.app.state.qa
        if body.generate:
            with provider_slot(request) as provider:
                result = service.answer(body.question, provider)
        else:
            result = service.answer(body.question)
        request.state.component = result.error_code or "github_docs"
        request.state.stages = result.measurement.model_dump(mode="json", include={"stages_ms", "calls", "model_cost_usd"})
        return render(result.model_dump(mode="json"), body.stream)
    if body.generate:
        raise HTTPException(422, "Generation is supported for the GitHub Docs collection.")
    if body.collection == "department":
        hits = request.app.state.knowledge.search(actor.department, body.question)
    elif request.app.state.cache:
        hits, request.state.cache = request.app.state.cache.search(
            request.app.state.private_manuals[actor.subject], body.question, actor.department + "/" + actor.subject)
    else:
        result = request.app.state.private_manuals[actor.subject].search(body.question, compact=True)
        hits, request.state.cache = result["passages"], result["cache"]
    evidence = [hit for hit in hits if qualifies(body.question, hit)][:3]
    result = {"mode": "extractive", "answer": evidence[0]["text"] if evidence else None,
              "status": "supported" if evidence else "insufficient_evidence", "citations": evidence}
    return render(result, body.stream)


def render(result, stream):
    if stream:
        return StreamingResponse(iter(["event: answer\ndata: " + json.dumps(result) + "\n\n"]),
                                 media_type="text/event-stream")
    return result


@router.get("/tickets")
def tickets(request: Request, actor: Actor, filters: Annotated[QueryTickets, Query()]):
    return query_tickets(ticket_path(request, actor), filters, include_recent=True)


@router.post("/tickets/drafts")
def draft(body: Draft, request: Request, actor: Actor):
    return prepare_ticket(ticket_path(request, actor), body.draft, body.thread_id, body.request_id)


@router.get("/approvals/{action_id}")
def review(action_id: ID, thread_id: ID, owner: Name, request: Request, actor: Actor):
    require_support(actor)
    return review_ticket(ticket_path(request, actor, owner), thread_id, action_id).model_dump(exclude={"destination"})


@router.post("/approvals")
def approve(body: Approval, request: Request, actor: Actor):
    require_support(actor)
    request.state.audit = {"reviewer": actor.subject, "decision": body.decision}
    result = decide_ticket(ticket_path(request, actor, body.owner), body.thread_id, body.action_id,
                           body.draft_hash, body.decision)
    return result.model_dump(exclude={"destination"})


@router.post("/agent/run")
def agent(body: AgentRequest, request: Request, actor: Actor):
    tools = ToolRegistry(ticket_path(request, actor), request.app.state.qa)
    if body.mode == "native":
        from enterprise_agent.agent.loop import NativeAgent
        with provider_slot(request) as provider:
            run = NativeAgent(provider(), tools).run(body.question, thread_id=body.thread_id, allow_draft=body.allow_draft)
        request.state.stages = {
            "tools": [event.model_dump(include={"name", "seconds", "ok", "error_code"}) for event in run.tool_events],
            "models": [event.model_dump(include={"seconds", "usage", "error_code"}) for event in run.model_events],
        }
        return {"mode": "native", **run.model_dump(mode="json")}
    return {"mode": "fixed", **run_fixed(body.question, tools)}


@contextmanager
def provider_slot(request):
    if os.getenv("SERVICE_ALLOW_PROVIDER") != "1":
        raise HTTPException(503, "The provider is disabled.")
    if not request.app.state.provider_slots.acquire(blocking=False):
        raise HTTPException(429, "Provider concurrency limit reached.")
    from enterprise_agent.provider import ProviderError, live_client
    try:
        request.state.component = "provider"
        yield lambda: live_client(None)
    except ProviderError as exc:
        raise HTTPException(503, exc.code) from exc
    finally:
        request.app.state.provider_slots.release()


@router.post("/documents", status_code=202)
def upload(body: Document, request: Request, actor: Actor):
    return enqueue(request, actor, body.document, body.content)


@router.post("/documents/{document}/pdf", status_code=202)
async def upload_pdf(document: Name, request: Request, actor: Actor):
    require_support(actor)
    if request.headers.get("content-type", "").split(";")[0] != "application/pdf":
        raise HTTPException(415, "Send a PDF body.")
    payload = bytearray()
    async for block in request.stream():
        if len(payload) + len(block) > 2 * 1024 * 1024:
            raise HTTPException(413, "PDF limit is 2 MiB.")
        payload.extend(block)
    if not payload.startswith(b"%PDF-"):
        raise HTTPException(422, "Invalid PDF header.")
    return await asyncio.to_thread(enqueue, request, actor, document, None, pdf=bytes(payload))


@router.post("/documents/{document}/restore/{revision}", status_code=202)
def restore(document: Name, revision: Digest, request: Request, actor: Actor):
    require_support(actor)
    content = request.app.state.knowledge.historical(actor.department, document, revision)
    if content is None:
        raise HTTPException(404, "Unknown revision.")
    return enqueue(request, actor, document, content)


@router.delete("/documents/{document}", status_code=202)
def retire(document: Name, request: Request, actor: Actor):
    return enqueue(request, actor, document, None)


def enqueue(request, actor, document, content, *, pdf=None):
    require_support(actor)
    try:
        task = request.app.state.knowledge.submit(actor.department, actor.subject, document, content, pdf=pdf)
    except OverflowError as exc:
        raise HTTPException(429, str(exc)) from exc
    return {"task_id": task}


@router.get("/tasks/{task_id}")
def task_status(task_id: ID, request: Request, actor: Actor):
    result = request.app.state.knowledge.status(actor.department, actor.subject, task_id)
    if result is None:
        raise HTTPException(404, "Unknown task.")
    return result


def configure(app: FastAPI):
    app.include_router(router)

    @app.get("/metrics", response_class=PlainTextResponse, dependencies=[Depends(monitor)])
    def metrics(request: Request):
        return request.app.state.metrics.render()

    @app.get("/ready")
    def ready(request: Request):
        if not request.app.state.identities:
            return JSONResponse({"status": "manuals_only"}, status_code=503)
        if request.app.state.worker.done():
            return JSONResponse({"status": "worker_unavailable"}, status_code=503)
        if request.app.state.pg_pool:
            request.state.component = "postgres"
            with request.app.state.pg_pool.connection() as pg:
                pg.execute("SELECT 1")
        else:
            for path in request.app.state.tickets.values():
                with connection(path, readonly=True) as db:
                    db.execute("SELECT id FROM seed_manifest LIMIT 1").fetchone()
        with connection(request.app.state.knowledge.path, readonly=True) as db:
            db.execute("SELECT id FROM tasks LIMIT 1").fetchone()
        return {"status": "ready"}

    @app.middleware("http")
    async def measure(request, call_next):
        trace = uuid4().hex
        start = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = trace
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            request.app.state.metrics.observe(getattr(route, "path", "unknown"), status, perf_counter()-start,
                                              getattr(request.state, "cache", None))
            log.info(json.dumps({"request_id": trace, "route": getattr(route, "path", "unknown"),
                                 "status": status, "component": getattr(request.state, "component", None),
                                 "cache": getattr(request.state, "cache", None), "audit": getattr(request.state, "audit", None),
                                 "stages": getattr(request.state, "stages", None), "latency_ms": round((perf_counter()-start)*1000, 2)}))

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"error": "INVALID_ARGUMENTS"}, status_code=422)

    @app.exception_handler(ToolError)
    async def tool_error(request, exc):
        if exc.code in {"ACTION_NOT_FOUND", "NOT_FOUND"}:
            status = 404
        elif exc.code.startswith("DB_"):
            status = 503
        else:
            status = 409
        return JSONResponse({"error": exc.code, "detail": str(exc)}, status_code=status)

    try:
        from psycopg import Error
        from psycopg_pool import PoolTimeout
    except ImportError:
        pass
    else:
        async def postgres_error(request, exc):
            return JSONResponse({"error": "POSTGRES_UNAVAILABLE"}, status_code=503)
        app.add_exception_handler(Error, postgres_error)
        app.add_exception_handler(PoolTimeout, postgres_error)

    @app.exception_handler(sqlite3.Error)
    async def database_error(request, exc):
        return JSONResponse({"error": "DATABASE_UNAVAILABLE"}, status_code=503)
