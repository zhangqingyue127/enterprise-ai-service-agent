"""Durable local orchestration of the shared M2 model, tool and human decision steps."""

import operator
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Annotated, Literal, TypedDict
from uuid import uuid4

from filelock import FileLock, Timeout
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context

from enterprise_agent.agent.contracts import CreateTicketDraft, Outcome, PendingDraft, ToolError
from enterprise_agent.agent.evidence import Selection, render_item
from enterprise_agent.agent.loop import AgentTurn, Limits, ModelEvent, NativeAgent, signature
from enterprise_agent.agent.tools import ToolRegistry
from enterprise_agent.db.approval import decide_ticket, reconcile_ticket, review_ticket
from enterprise_agent.db.repository import encode_draft, transaction
from enterprise_agent.db.store import DEFAULT_DB
from enterprise_agent.llm import Contract, LLMClient, ToolCall


class HumanEvent(Contract):
    thread_id: str
    action_id: str
    draft_hash: str
    decision: Literal["approve", "reject"]


class State(TypedDict, total=False):
    turn: str
    limits: dict
    active_seconds: float
    nodes: Annotated[list[str], operator.add]
    event: dict
    receipt: dict
    direct: Literal["draft", "ticket", "agent"]


_EXACT_TICKET = re.compile(r"(?:(?:show|find|get|look up) (?:ticket )?|ticket )?(SYN-\d{4}|TKT-[a-f0-9]{32})[.?]?",
                           re.IGNORECASE | re.ASCII)


def checkpoint_path(db_path: Path) -> Path:
    if db_path.resolve() == DEFAULT_DB.resolve():
        return DEFAULT_DB.with_name("checkpoints.sqlite3")
    return db_path.with_name(db_path.name + ".checkpoints.sqlite3")


def bind_store(conn: sqlite3.Connection, path: Path, tickets: Path) -> None:
    # Refuse to populate a foreign SQLite file or redirect an existing workflow to another business DB.
    marker = 0x47525048
    try:
        binding = Path(os.path.relpath(tickets.resolve(), path.parent.resolve())).as_posix()
    except ValueError:  # Separate Windows drives.
        binding = tickets.resolve().as_posix()
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        ident = conn.execute("PRAGMA application_id").fetchone()[0]
        if ident == 0 and not conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            conn.execute(f"PRAGMA application_id={marker}")
            conn.execute("CREATE TABLE workflow_store (business_db TEXT NOT NULL)")
            conn.execute("INSERT INTO workflow_store VALUES (?)", (binding,))
            conn.execute("CREATE TABLE model_attempts (run_id TEXT, turn INTEGER, PRIMARY KEY(run_id,turn))")
        elif ident != marker or conn.execute("SELECT business_db FROM workflow_store").fetchone() != (binding,):
            raise ToolError("CHECKPOINT_STORE", "Choose a separate checkpoint database bound to this ticket database.")
        conn.execute("CREATE TABLE IF NOT EXISTS tool_results (run_id TEXT, signature TEXT, result TEXT, "
                     "PRIMARY KEY(run_id,signature))")


class CheckpointTools(ToolRegistry):
    """Retain individual tool outcomes when a process stops partway through a batch."""

    def __init__(self, db: Path, checkpoints: Path):
        super().__init__(db)
        self.checkpoints = checkpoints

    def execute(self, name, arguments, *, thread_id, request_id):
        key = signature(ToolCall(id="checkpoint", name=name, arguments=arguments))
        identity = (request_id, key)
        with closing(sqlite3.connect(self.checkpoints)) as conn:
            with conn:
                fresh = conn.execute("INSERT OR IGNORE INTO tool_results(run_id,signature) VALUES(?,?)", identity).rowcount
            if fresh:
                result = super().execute(name, arguments, thread_id=thread_id, request_id=request_id)
            else:
                raw, = conn.execute("SELECT result FROM tool_results WHERE run_id=? AND signature=?", identity).fetchone()
                if raw is not None:
                    return Outcome.model_validate_json(raw)
                result = self._interrupted_result(name, arguments, thread_id, request_id)
            with conn:
                conn.execute("UPDATE tool_results SET result=? WHERE run_id=? AND signature=?",
                             (result.model_dump_json(), *identity))
            return result

    def _interrupted_result(self, name, arguments, thread_id, request_id):
        if name == "create_ticket_draft":
            # A process may have died after the business commit but before saving its tool result.
            with transaction(self.db_path) as db:
                row = db.execute("SELECT action_id FROM approvals WHERE thread_id=? AND request_id=?",
                                 (thread_id, request_id)).fetchone()
            if row:
                review = review_ticket(self.db_path, thread_id, row[0])
                _, digest = encode_draft(CreateTicketDraft.model_validate(arguments))
                if review.state == "pending" and review.draft_hash == digest:
                    pending = PendingDraft(**review.model_dump(include=set(PendingDraft.model_fields)))
                    return Outcome(ok=True, data=pending, message="Recovered the existing pending draft.")
        return Outcome(ok=False, error_code="TOOL_OUTCOME_UNKNOWN", message="The interrupted tool has no saved result.")


def validate_event(turn: AgentTurn, event: HumanEvent, receipt: dict | None = None) -> None:
    p = turn.run.pending
    reviewed = p.model_dump() if p else (receipt or {})
    if (event.thread_id, event.action_id, event.draft_hash) != (
            turn.run.thread_id, reviewed.get("action_id"), reviewed.get("draft_hash")):
        raise ToolError("DECISION_MISMATCH", "Thread, action and reviewed hash must match the checkpoint.")


class Workflow:
    def __init__(self, db: Path, checkpoints: Path, saver: BaseCheckpointSaver, client: LLMClient | None,
                 registry: ToolRegistry | None = None):
        self.db, self.checkpoints, self.client = db, checkpoints, client
        self.registry = registry if registry is not None else ToolRegistry(db)
        graph = StateGraph(State)
        graph.add_node("model", self._model)
        graph.add_node("tools", self._tools)
        graph.add_node("review", self._review)
        graph.add_node("decision", self._decision)
        routes = {"model": "model", "tools": "tools", "review": "review", "end": END}
        for source in (START, "model", "tools"):
            graph.add_conditional_edges(source, self._route, routes)
        graph.add_edge("review", "decision")
        graph.add_edge("decision", END)
        self.graph = graph.compile(checkpointer=saver)

    @staticmethod
    def _route(state: State) -> str:
        turn = AgentTurn.model_validate_json(state["turn"])
        if turn.run.status == "NEEDS_APPROVAL":
            return "review"
        if turn.run.status != "RUNNING":
            return "end"
        return "tools" if turn.calls else "model"

    def _step(self, state: State, *, model: bool) -> dict:
        turn = AgentTurn.model_validate_json(state["turn"])
        limits = Limits.model_validate(state["limits"])
        elapsed = state["active_seconds"]
        start = monotonic()
        deadline = start + limits.seconds - elapsed
        engine = NativeAgent(self.client, self.registry, limits=limits)
        if model:
            if self.client is None:
                raise ToolError("PROVIDER_REQUIRED", "Continue this question with an explicitly enabled provider.")
            if start < deadline and len(turn.run.model_events) < limits.model_calls:
                # An interrupted provider call has unknown billing/outcome. Reserve it durably before sending.
                with closing(sqlite3.connect(self.checkpoints)) as db, db:
                    reserved = db.execute("INSERT OR IGNORE INTO model_attempts VALUES(?,?)",
                                          (turn.run.run_id, len(turn.run.model_events) + 1)).rowcount
                if not reserved:
                    turn.run.model_events.append(ModelEvent(error_code="MODEL_OUTCOME_UNKNOWN"))
                    turn.run.finish("ERROR", "MODEL_OUTCOME_UNKNOWN", "The prior provider request has no saved result.")
            if turn.run.status == "RUNNING":
                engine.model_step(turn, deadline)
        else:
            engine.tool_step(turn, deadline)
            if state["direct"] != "agent" and turn.run.status == "RUNNING":
                outcome = turn.run.tool_events[-1]
                if state["direct"] == "ticket" and outcome.ok:
                    record = next(e for e in turn.run.evidence.values() if e.kind == "ticket")
                    turn.run.selections = [Selection(ref=record.ref)]
                    turn.run.finish("COMPLETED", "TICKET_LOOKUP", render_item(record))
                else:
                    status = "INSUFFICIENT_EVIDENCE" if outcome.error_code == "NOT_FOUND" else "ERROR"
                    turn.run.finish(status, outcome.error_code or "TOOL_FAILURE", outcome.message)
        return {"turn": turn.model_dump_json(), "active_seconds": elapsed + monotonic() - start,
                "nodes": ["model" if model else "tools"]}

    def _model(self, state: State) -> dict:
        return self._step(state, model=True)

    def _tools(self, state: State) -> dict:
        return self._step(state, model=False)

    @staticmethod
    def _review(state: State) -> dict:
        turn = AgentTurn.model_validate_json(state["turn"])
        # LangGraph re-enters this node on resume. No side effects precede the interrupt.
        signal = interrupt(turn.run.pending.model_dump())
        if signal == {"reconcile": True}:
            return {"event": signal, "nodes": ["review"]}
        event = HumanEvent.model_validate(signal)
        validate_event(turn, event)
        return {"event": event.model_dump(), "nodes": ["review"]}

    def _decision(self, state: State) -> dict:
        turn = AgentTurn.model_validate_json(state["turn"])
        if state["event"] == {"reconcile": True}:
            p = turn.run.pending
            receipt = reconcile_ticket(self.db, turn.run.thread_id, p.action_id, p.draft_hash)
        else:
            event = HumanEvent.model_validate(state["event"])
            validate_event(turn, event)
            try:
                receipt = decide_ticket(self.db, event.thread_id, event.action_id, event.draft_hash, event.decision)
            except ToolError as exc:
                if exc.code != "DECISION_CONFLICT":
                    raise
                receipt = reconcile_ticket(self.db, event.thread_id, event.action_id, event.draft_hash)
        status, answer = {"committed": ("COMPLETED", f"Ticket created: {receipt.ticket_id}"),
                          "rejected": ("REJECTED", "Draft rejected. No ticket was created."),
                          "expired": ("EXPIRED", "Draft expired. No ticket was created.")}[receipt.state]
        turn.run.finish(status, receipt.state.upper(), answer)
        turn.run.pending = None
        return {"turn": turn.model_dump_json(), "receipt": receipt.model_dump(), "nodes": ["decision"]}

    @contextmanager
    def _thread(self, thread_id: str):
        if not thread_id.strip() or len(thread_id) > 128:
            raise ToolError("INVALID_THREAD", "Supply a thread ID of 1 to 128 characters.")
        key = sha256(thread_id.encode()).hexdigest()
        lock = FileLock(str(self.checkpoints) + "." + key + ".lock", timeout=5)
        try:
            with lock, tracing_context(enabled=False):
                yield {"configurable": {"thread_id": thread_id}, "recursion_limit": 24}
        except Timeout as exc:
            raise ToolError("THREAD_BUSY", "Another process is handling this thread. Retry shortly.") from exc

    def _snapshot(self, config):
        snap = self.graph.get_state(config)
        if not snap.values:
            raise ToolError("THREAD_NOT_FOUND", "No saved workflow for this thread.")
        return snap

    def _view(self, config) -> dict:
        snap = self._snapshot(config)
        turn = AgentTurn.model_validate_json(snap.values["turn"])
        return {"run": turn.run.model_dump(mode="json"), "nodes": snap.values["nodes"], "next": list(snap.next),
                "interrupted": bool(snap.interrupts), "active_seconds": snap.values["active_seconds"],
                "receipt": snap.values.get("receipt")}

    def start(self, thread_id: str, *, question: str | None = None, draft: CreateTicketDraft | None = None,
              allow_draft: bool = False, limits: Limits | None = None) -> dict:
        if (question is None) == (draft is None):
            raise ToolError("INVALID_INPUT", "Supply one question or one structured draft.")
        with self._thread(thread_id) as config:
            if self.graph.get_state(config).values:
                raise ToolError("THREAD_EXISTS", "Recover the existing thread or start with a new thread ID.")
            turn = NativeAgent.begin(question if question is not None else "Prepare the reviewed form as a draft.",
                                     thread_id=thread_id, allow_draft=allow_draft or draft is not None)
            direct = "agent"
            if draft is not None:
                direct = "draft"
                turn.calls = (ToolCall(id=uuid4().hex, name="create_ticket_draft", arguments=draft.model_dump()),)
            elif match := _EXACT_TICKET.fullmatch(question.strip()):
                direct = "ticket"
                prefix, value = match[1].split("-")
                turn.calls = (ToolCall(id=uuid4().hex, name="query_tickets",
                                       arguments={"ticket_id": prefix.upper() + "-" + value.lower()}),)
            elif turn.run.status == "RUNNING" and self.client is None:
                raise ToolError("PROVIDER_REQUIRED", "Use an exact ticket ID offline or explicitly enable the provider.")
            self.graph.invoke({"turn": turn.model_dump_json(), "direct": direct, "nodes": ["start"],
                               "limits": (limits or Limits()).model_dump(), "active_seconds": 0.0},
                              config, durability="sync")
            return self._view(config)

    def inspect(self, thread_id: str) -> dict:
        with self._thread(thread_id) as config:
            return self._view(config)

    def recover(self, thread_id: str) -> dict:
        with self._thread(thread_id) as config:
            snap = self._snapshot(config)
            if snap.interrupts:
                p = AgentTurn.model_validate_json(snap.values["turn"]).run.pending
                if review_ticket(self.db, thread_id, p.action_id).state != "pending":
                    self.graph.invoke(Command(resume={"reconcile": True}), config, durability="sync")
            elif snap.next:
                self.graph.invoke(None, config, durability="sync")
            return self._view(config)

    def resume(self, event: HumanEvent) -> dict:
        with self._thread(event.thread_id) as config:
            snap = self._snapshot(config)
            turn = AgentTurn.model_validate_json(snap.values["turn"])
            validate_event(turn, event, snap.values.get("receipt"))
            if snap.next and snap.values.get("event") not in (None, {"reconcile": True}, event.model_dump()):
                raise ToolError("DECISION_CONFLICT", "A different decision was already recorded.")
            review = review_ticket(self.db, event.thread_id, event.action_id)
            if event.draft_hash != review.draft_hash:
                raise ToolError("STALE_DRAFT", "The stored draft differs from the reviewed version.")
            if (review.state, event.decision) in {("committed", "reject"), ("rejected", "approve")}:
                raise ToolError("DECISION_CONFLICT", f"The ticket action is already {review.state}.")
            if snap.interrupts:
                self.graph.invoke(Command(resume=event.model_dump()), config, durability="sync")
            elif snap.next:
                if not snap.values.get("event"):
                    raise ToolError("NOT_WAITING", "Recover the workflow to its review step first.")
                self.graph.invoke(None, config, durability="sync")
            elif not snap.values.get("receipt"):
                raise ToolError("NOT_WAITING", "This workflow has no approval to resume.")
            result = self._view(config)
            if (result["receipt"]["state"], event.decision) in {("committed", "reject"), ("rejected", "approve")}:
                raise ToolError("DECISION_CONFLICT", "A different decision reached the business database first.")
            return result


@contextmanager
def open_workflow(db: Path, checkpoints: Path | None = None, client: LLMClient | None = None):
    path = (checkpoints or checkpoint_path(db)).resolve()
    if path == db.resolve() or (path.exists() and db.exists() and path.samefile(db)):
        raise ToolError("CHECKPOINT_STORE", "Use separate SQLite files for tickets and checkpoints.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, check_same_thread=False, timeout=5)) as conn:
        bind_store(conn, path, db)
        yield Workflow(db, path, SqliteSaver(conn), client, CheckpointTools(db, path))
