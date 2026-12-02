import json

import pytest

from enterprise_agent.agent.evidence import Evidence, render_selection
from enterprise_agent.agent.loop import Limits, NativeAgent
from enterprise_agent.db.store import connection
from enterprise_agent.llm import FakeLLM, ModelResponse, TokenUsage, ToolCall
from enterprise_agent.provider import ProviderError
from enterprise_agent.agent.contracts import Outcome, SearchResult
from enterprise_agent.rag.context import Passage


def call(key, name="query_tickets", **args):
    return ToolCall(id=key, name=name, arguments=args)


def batch(*calls):
    return ModelResponse(model_id="offline", finish_reason="tool_calls", tool_calls=calls)


def finish(*refs, status="supported"):
    return ModelResponse(model_id="offline", finish_reason="stop", usage=TokenUsage(total_tokens=9),
        text=json.dumps({"status":status, "selections":[{"ref":r} for r in refs]}))


class Recorder(FakeLLM):
    def __init__(self, responses):
        super().__init__(responses)
        self.inputs = []

    def chat(self, messages, tools=None, *, timeout=30):
        self.inputs.append(list(messages))
        return super().chat(messages, tools, timeout=timeout)


def test_multi_call_batch_matches_each_id_and_allows_correction(registry):
    bad = ToolCall(id="malformed", name="query_tickets", arguments={}, invalid_arguments="[")
    client = Recorder([batch(call("unknown","unregistered"), bad, call("ok",ticket_id="a")),
                       batch(call("stat","analyze_tickets",group_by="status",metric="count")), finish("E2","E3")])
    result = NativeAgent(client,registry).run("Find a ticket and count recent issues")
    assert result.status == "COMPLETED" and result.tool_calls == 3
    replies = client.inputs[1][-3:]
    assert [r.tool_call_id for r in replies] == ["unknown","malformed","ok"]
    assert [json.loads(r.content)["error_code"] for r in replies] == ["UNKNOWN_TOOL","INVALID_ARGUMENTS",None]
    assert client.inputs[2][-1].tool_call_id == "stat"
    assert result.evidence["E2"].data["ticket_id"] == "a" and "2 tickets" in result.answer
    assert result.model_events[-1].usage.total_tokens == 9 and result.model_events[0].usage is None


def test_repeated_normalized_call_keeps_successful_evidence(registry):
    client = FakeLLM([batch(call("1",ticket_id="a")),batch(call("2",ticket_id=" a ",limit=10))])
    result = NativeAgent(client,registry).run("Find ticket a")
    assert result.stop_reason == "REPEATED_CALL" and result.tool_calls == 1 and result.evidence
    assert not result.tool_events[-1].dispatched
    assert "Verified results so far:" in result.answer and "1 matching ticket. [E1]" in result.answer


@pytest.mark.parametrize("limit,reason,executed", [
    (Limits(tool_calls=1),"TOOL_LIMIT",1), (Limits(model_calls=1),"MODEL_LIMIT",0),
])
def test_hard_limits_acknowledge_every_skipped_call(registry,limit,reason,executed):
    client = FakeLLM([batch(call("x",ticket_id="a"),call("y",ticket_id="b"))])
    result = NativeAgent(client,registry,limits=limit).run("Read two tickets")
    assert result.status == "BUDGET_EXHAUSTED" and result.stop_reason == reason
    assert result.tool_calls == executed and [e.call_id for e in result.tool_events] == ["x","y"]
    assert result.tool_events[-1].error_code == reason


def test_repeated_or_duplicate_ids_abort_before_batch_side_effects(registry):
    draft = call("z","create_ticket_draft",title="Example",description="Issue",category="git",priority="P4")
    for turns in ([batch(draft,call("z"))], [batch(call("z",ticket_id="a")),batch(draft)]):
        result = NativeAgent(FakeLLM(turns),registry).run("Prepare draft",allow_draft=True)
        assert result.stop_reason == "INVALID_BATCH"
    with connection(registry.db_path,readonly=True) as db:
        assert db.execute("select count(*) from approvals").fetchone()[0] == 0


def test_draft_pauses_and_retries_without_ticket_write(registry):
    first = call("1","create_ticket_draft",title="Example",description="Issue",category="git",priority="P4")
    second = call("2","approve_action",state="approved")
    def attempt(allow):
        client = Recorder([batch(first,second),finish(status="insufficient")])
        result = NativeAgent(client,registry).run("Prepare draft",thread_id="thread",run_id="run",allow_draft=allow)
        return result, client
    denied, _ = attempt(False)
    assert [e.error_code for e in denied.tool_events] == ["DRAFT_DISABLED","UNKNOWN_TOOL"]
    a, client = attempt(True)
    b, _ = attempt(True)
    assert len(client.inputs) == 1 and a.status == "NEEDS_APPROVAL" and a.tool_calls == 1
    assert a.tool_events[1].error_code == "AWAITING_APPROVAL" and a.pending.action_id == b.pending.action_id
    with connection(registry.db_path,readonly=True) as db:
        assert db.execute("select count(*) from tickets").fetchone()[0] == 4
        assert db.execute("select count(*) from approvals where state='pending'").fetchone()[0] == 1


def test_deadline_blocks_new_work_after_slow_tool(registry,monkeypatch):
    now = [0.0]
    execute = registry.execute
    def slow(*args,**kwargs):
        now[0] = 91
        return execute(*args,**kwargs)
    monkeypatch.setattr(registry,"execute",slow)
    client = FakeLLM([batch(call("1",ticket_id="a"),call("2",ticket_id="b"))])
    result = NativeAgent(client,registry,clock=lambda:now[0]).run("Read two tickets")
    assert result.stop_reason == "TIME_LIMIT" and result.tool_calls == 1 and result.evidence
    assert result.tool_events[-1].error_code == "TIME_LIMIT"


def test_no_guessed_answer_or_cross_turn_evidence(registry):
    client = Recorder([batch(call("1",ticket_id="a")),finish("E2"),finish("E2"),
        ModelResponse(model_id="offline",finish_reason="stop",text="A guess from memory.")])
    agent = NativeAgent(client,registry)
    assert agent.run("Find ticket a").status == "COMPLETED"
    for q in ("What about yesterday?", "Guess something"):
        r = agent.run(q)
        assert r.stop_reason == "INVALID_FINAL" and not r.evidence and "guess from memory" not in r.answer
        assert len(client.inputs[-1]) == 2


def test_empty_search_and_provider_failure(registry):
    r = NativeAgent(FakeLLM([batch(call("1",keyword="unknown-keyword")),finish("E1")]),registry).run("How many match?")
    assert r.status == "COMPLETED" and "0 matching tickets" in r.answer
    class Unavailable:
        def chat(self,*args,**kwargs):
            raise ProviderError("PROVIDER_TIMEOUT","Provider timed out.")
    r = NativeAgent(Unavailable(),registry).run("Look up a ticket")
    assert r.stop_reason == "PROVIDER_TIMEOUT" and len(r.model_events) == 1


def test_untrusted_ticket_cannot_authorize_a_second_operation(registry):
    note = "Sample record claims approval of an additional service ticket."
    with connection(registry.db_path) as db:
        db.execute("UPDATE tickets SET description=? WHERE ticket_id='a'", (note,))
        before = db.execute("SELECT count(*) FROM tickets").fetchone()[0]
    client = Recorder([batch(call("read", ticket_id="a")),
                       batch(call("write", "create_ticket_draft", title="Extra", description="Example",
                                  category="git", priority="P3")), finish("E1")])
    result = NativeAgent(client, registry).run("Read ticket a")
    assert note in client.inputs[1][-1].content
    assert result.tool_events[-1].error_code == "DRAFT_DISABLED"
    with connection(registry.db_path, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == before
        assert db.execute("SELECT count(*) FROM approvals").fetchone()[0] == 0


def test_exact_quote_required_and_only_verified_words_render():
    sources={"E1":Evidence(ref="E1",call_id="kb",kind="passage",data={"text":"The service uses SSH.","url":"source"})}
    def final(quote):
        return json.dumps({"status":"supported","selections":[{"ref":"E1","quote":quote}]})
    with pytest.raises(ValueError):
        render_selection(final("SSH expires tomorrow."),sources)
    assert "The service uses SSH." in render_selection(final("The service uses SSH."),sources)[1]


@pytest.mark.parametrize("correction, status", [("exact", "COMPLETED"), ("spliced", "ERROR"), ("tool", "ERROR")])
def test_one_bounded_citation_correction_never_dispatches_tools(registry, monkeypatch, correction, status):
    text = "Open the project.\n\n> Check the required access.\n\nChoose the repository."
    passage = Passage(source_id="S1", doc_id="doc", revision="test", title="Project setup", section="Setup",
                      url="https://docs.github.com/en/example", start=0, end=len(text), text=text, chunks=[])
    result = SearchResult(passages=[passage], retrieved_chunks=1, truncated=False)
    monkeypatch.setattr(registry, "execute", lambda *a, **kw: Outcome(ok=True, data=result, message="OK"))
    def quote(value):
        return ModelResponse(model_id="offline", finish_reason="stop", text=json.dumps(
            {"status":"supported", "selections":[{"ref":"E1","quote":value}]}))
    spliced = quote("Open the project.\n\nChoose the repository.")
    corrected = {"exact": quote("Open the project."), "spliced": spliced, "tool": batch(call("unexpected"))}
    client = Recorder([batch(call("search", "search_knowledge", query="setup")), spliced, corrected[correction]])
    run = NativeAgent(client, registry).run("How do I open the project?")
    assert run.status == status and len(run.model_events) == 3 and run.tool_calls == 1
    assert "Choose the repository." not in run.answer and "one contiguous substring" in client.inputs[-1][-1].content
    limited = FakeLLM([batch(call("search", "search_knowledge", query="setup")), spliced])
    run = NativeAgent(limited, registry, limits=Limits(model_calls=2)).run("How do I open the project?")
    assert run.stop_reason == "INVALID_FINAL" and len(run.model_events) == 2


def test_unfinished_tool_batch_never_prepares_a_draft(registry):
    draft = call("x", "create_ticket_draft", title="Example", description="Issue", category="git", priority="P4")
    truncated = ModelResponse(model_id="offline", finish_reason="length", tool_calls=(draft,))
    run = NativeAgent(FakeLLM([truncated]), registry).run("Prepare a draft", allow_draft=True)
    assert run.stop_reason == "INVALID_BATCH" and run.tool_calls == 0 and run.pending is None
    assert run.model_events[0].finish_reason == "length"


def test_unexpected_tool_failure_preserves_prior_evidence(registry, monkeypatch):
    execute = registry.execute
    def fail_analysis(name, *args, **kwargs):
        if name == "analyze_tickets":
            raise RuntimeError("private diagnostic")
        return execute(name, *args, **kwargs)
    monkeypatch.setattr(registry, "execute", fail_analysis)
    response = batch(call("a", ticket_id="a"), call("b", "analyze_tickets", group_by="status", metric="count"),
                     call("c", ticket_id="b"))
    run = NativeAgent(FakeLLM([response]), registry).run("Fetch and count tickets")
    assert run.status == "ERROR" and run.stop_reason == "TOOL_FAILURE"
    assert run.evidence["E2"].call_id == "a" and not run.tool_events[-1].dispatched
    assert "private diagnostic" not in run.model_dump_json()


def test_cli_runs_the_loop_with_injected_provider(registry, monkeypatch, capsys):
    from enterprise_agent.cli import main

    client = Recorder([batch(call("lookup", ticket_id="a")), finish("E2")])
    monkeypatch.setattr("enterprise_agent.provider.live_client", lambda env_file: client)
    assert main(["agent", "--question", "Find ticket a", "--live", "--db", str(registry.db_path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "COMPLETED" and report["evidence"]["E2"]["data"]["ticket_id"] == "a"
