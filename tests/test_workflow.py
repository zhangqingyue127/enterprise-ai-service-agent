import json
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("langgraph.checkpoint.sqlite", reason="Install the graph extra")
from langgraph.checkpoint.memory import InMemorySaver

from enterprise_agent.agent import workflow
from enterprise_agent.agent.contracts import CreateTicketDraft, ToolError
from enterprise_agent.agent.loop import Limits, NativeAgent
from enterprise_agent.agent.workflow import HumanEvent, open_workflow
from enterprise_agent.db.approval import decide_ticket
from enterprise_agent.db.store import connection
from enterprise_agent.llm import FakeLLM, ModelResponse, ToolCall


DRAFT = CreateTicketDraft(title="Training repository", description="Check read access.", category="access",
                          priority="P3", doc_ids=["a"])


def event(view, choice="approve"):
    p = view["run"]["pending"]
    return HumanEvent(thread_id=p["thread_id"], action_id=p["action_id"], draft_hash=p["draft_hash"], decision=choice)


def counts(path):
    with connection(path, readonly=True) as db:
        return (db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0],
                dict(db.execute("SELECT state,COUNT(*) FROM approvals GROUP BY state")))


def test_step_parity_and_isolated_reads(registry):
    calls = [ModelResponse(model_id="offline", finish_reason="tool_calls", tool_calls=(
        ToolCall(id="t", name="query_tickets", arguments={"ticket_id": "a"}),)),
        ModelResponse(model_id="offline", finish_reason="stop",
                      text=json.dumps({"status": "supported", "selections": [{"ref": "E2"}]}))]
    native = NativeAgent(FakeLLM(calls), registry).run("Find ticket a")
    with open_workflow(registry.db_path, client=FakeLLM(calls)) as g:
        view = g.start("first", question="Find ticket a")
        second = g.start("second", question="hello")
        assert view["nodes"] == ["start", "model", "tools", "model"]
        assert view["run"]["answer"] == native.answer and len(view["run"]["model_events"]) == 2
        assert second["run"]["evidence"] == {} and second["nodes"] == ["start"]
        with pytest.raises(ToolError, match="existing thread"):
            g.start("first", question="replace")


def test_exact_ticket_route_only_for_whole_request(registry, tmp_path):
    with connection(registry.db_path) as db:
        db.execute("UPDATE tickets SET ticket_id='SYN-0011' WHERE ticket_id='late'")
    g = workflow.Workflow(registry.db_path, tmp_path / "local", InMemorySaver(), None)
    view = g.start("read", question="Show ticket syn-0011.")
    assert view["nodes"] == ["start", "tools"] and view["run"]["stop_reason"] == "TICKET_LOOKUP"
    assert view["run"]["model_events"] == [] and "SYN-0011" in view["run"]["answer"]
    assert g.start("missing", question="SYN-0099")["run"]["status"] == "INSUFFICIENT_EVIDENCE"
    with pytest.raises(ToolError, match="enable the provider"):
        g.start("compound", question="Show ticket SYN-0011 and related guidance.")


def test_tool_budget_survives_node_boundary(registry):
    reply = ModelResponse(model_id="offline", finish_reason="tool_calls", tool_calls=tuple(
        ToolCall(id=key, name="query_tickets", arguments={"ticket_id": key}) for key in ("a", "b")))
    with open_workflow(registry.db_path, client=FakeLLM([reply])) as g:
        run = g.start("budget", question="Fetch a and b", limits=Limits(tool_calls=1))["run"]
    assert run["stop_reason"] == "TOOL_LIMIT" and run["tool_calls"] == 1 and run["evidence"]


def test_model_draft_requires_real_resume(registry):
    reply = ModelResponse(model_id="offline", finish_reason="tool_calls", tool_calls=(
        ToolCall(id="t", name="create_ticket_draft", arguments=DRAFT.model_dump()),))
    path = registry.db_path
    with open_workflow(path, client=FakeLLM([reply])) as g:
        view = g.start("first", question="Prepare a ticket", allow_draft=True)
        assert view["nodes"] == ["start", "model", "tools"] and view["interrupted"]
        assert g.recover("first")["interrupted"] and counts(path) == (4, {"pending": 1})
    with open_workflow(path) as g:
        done = g.resume(event(view, "reject"))
        assert done["run"]["status"] == "REJECTED" and not done["next"]
        assert counts(path) == (4, {"rejected": 1})


def test_thread_hash_replay_and_parallel_confirm(registry):
    path = registry.db_path
    with open_workflow(path) as g:
        first = g.start("one", draft=DRAFT)
        g.start("two", draft=DRAFT)
        for changes in ({"thread_id": "two"}, {"action_id": "unrelated"}, {"draft_hash": "0" * 64}):
            with pytest.raises(ToolError, match="match the checkpoint"):
                g.resume(event(first).model_copy(update=changes))
        assert counts(path) == (4, {"pending": 2})
    def confirm():
        with open_workflow(path) as g:
            return g.resume(event(first))["receipt"]
    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(confirm) for _ in range(2)]
        assert futures[0].result() == futures[1].result()
    assert counts(path) == (5, {"committed": 1, "pending": 1})
    with open_workflow(path) as g:
        with pytest.raises(ToolError) as conflict:
            g.resume(event(first, "reject"))
        assert conflict.value.code == "DECISION_CONFLICT"


def test_replay_after_draft_and_ticket_commits(registry, monkeypatch):
    path = registry.db_path
    tool_step = NativeAgent.tool_step
    def crash_after_draft(*args):
        tool_step(*args)
        raise RuntimeError("interrupt process after draft")
    with monkeypatch.context() as patch, open_workflow(path) as g:
        patch.setattr(NativeAgent, "tool_step", crash_after_draft)
        with pytest.raises(RuntimeError, match="after draft"):
            g.start("crash", draft=DRAFT)
    assert counts(path) == (4, {"pending": 1})
    def crash_after_commit(*args):
        decide_ticket(*args)
        raise RuntimeError("interrupt process after commit")
    with monkeypatch.context() as patch, open_workflow(path) as g:
        paused = g.recover("crash")
        assert paused["interrupted"] and counts(path) == (4, {"pending": 1})
        patch.setattr(workflow, "decide_ticket", crash_after_commit)
        with pytest.raises(RuntimeError, match="after commit"):
            g.resume(event(paused))
    assert counts(path) == (5, {"committed": 1})
    with open_workflow(path) as g:
        assert g.inspect("crash")["next"] == ["decision"]
        recovered = g.recover("crash")
        assert recovered["receipt"] == g.resume(event(paused))["receipt"]
        assert recovered["nodes"] == ["start", "tools", "review", "decision"]
    assert counts(path) == (5, {"committed": 1})


def test_uncertain_model_request_is_never_reissued(registry):
    class Interrupted:
        calls = 0
        def chat(self, *args, **kwargs):
            self.calls += 1
            raise SystemExit("crash after send")
    client = Interrupted()
    with open_workflow(registry.db_path, client=client) as g:
        with pytest.raises(SystemExit):
            g.start("model-crash", question="How many tickets?")
    with open_workflow(registry.db_path, client=client) as g:
        run = g.recover("model-crash")["run"]
        assert run["stop_reason"] == "MODEL_OUTCOME_UNKNOWN" and client.calls == 1


def test_uncertain_draft_is_recovered_without_dispatching_twice(registry, monkeypatch):
    path = registry.db_path
    original = workflow.ToolRegistry.execute
    attempts = []
    def stop_after_write(self, name, *args, **kwargs):
        attempts.append(name)
        original(self, name, *args, **kwargs)
        raise SystemExit("process stopped before saving tool result")
    with monkeypatch.context() as patch, open_workflow(path) as g:
        patch.setattr(workflow.ToolRegistry, "execute", stop_after_write)
        with pytest.raises(SystemExit):
            g.start("restore-draft", draft=DRAFT)
    with open_workflow(path) as g:
        view = g.recover("restore-draft")
        assert view["interrupted"] and "Recovered" in view["run"]["tool_events"][0]["message"]
    assert counts(path) == (4, {"pending": 1}) and attempts == ["create_ticket_draft"]


@pytest.mark.parametrize("close", ["expired", "rejected", "committed"])
def test_reconcile_persisted_business_outcome(registry, monkeypatch, close):
    path = registry.db_path
    with open_workflow(path) as g:
        p = g.start("thread", draft=DRAFT)["run"]["pending"]
        if close == "expired":
            monkeypatch.setattr("enterprise_agent.db.approval._utc_now", lambda: p["expires_at"])
        else:
            decide_ticket(path, "thread", p["action_id"], p["draft_hash"], "reject" if close == "rejected" else "approve")
        result = g.recover("thread")
        assert result["receipt"]["state"] == close and not result["next"]
    assert counts(path) == (5 if close == "committed" else 4, {close: 1})


def test_checkpoint_cannot_be_business_db_or_rebound(registry, tmp_path):
    path = registry.db_path
    with pytest.raises(ToolError, match="separate"):
        with open_workflow(path, path):
            pass
    checkpoints = tmp_path / "checkpoints.sqlite3"
    with open_workflow(path, checkpoints):
        pass
    with pytest.raises(ToolError, match="bound"):
        with open_workflow(tmp_path / "other.sqlite3", checkpoints):
            pass
