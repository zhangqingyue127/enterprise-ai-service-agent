import json
from types import SimpleNamespace

import pytest

from enterprise_agent.llm import FakeLLM, ModelResponse
from enterprise_agent.rag.context import Passage
from enterprise_agent.rag.interactive_qa import InteractiveQA, question_parts
from enterprise_agent.rag.online_docs import OnlineEvidence


def provider(*turns):
    client = FakeLLM([ModelResponse(model_id="scripted", finish_reason="stop",
        text=json.dumps({"parts": [{"id": i, "claims": [
            {"source_id": source, "quote": quote} for source, quote in claims]}
            for i, claims in turn]})) for turn in turns])
    return lambda: client


def passage(doc, start, end, id=1):
    return Passage(source_id=f"S{id}", doc_id=doc["doc_id"], title=doc["title"], revision=doc["revision"],
        section=doc["title"], url=doc["source_url"], start=start, end=end, text=doc["content"][start:end], chunks=[])


@pytest.mark.parametrize("strategy,spans", [
    ("dense", [("testing-your-ssh-connection", 31, 2603), ("about-ssh", 3219, 3282),
               ("adding-a-new-ssh-key-to-your-github-account", 2628, 3932)]),
    ("hybrid_rrf", [("testing-your-ssh-connection",31,1181), ("error-permission-denied-publickey",744,1345),
                    ("checking-for-existing-ssh-keys",431,1786), ("about-ssh",13,1464),
                    ("error-permission-denied-publickey",6874,7836)])])
def test_r09_recorded_intervals_recover_both_source_facts(monkeypatch, strategy, spans):
    svc = InteractiveQA(strategy=strategy)
    if not (svc.root / "data/processed/documents.jsonl").exists():
        pytest.skip("Reviewed article snapshot is unavailable")
    q = "During first-time SSH setup, which line of verbose output confirms the default destination and port, and what must I compare before accepting the host prompt?"
    docs = svc.articles.docs
    original = [passage(docs["ghdocs-" + name], a, b, i) for i, (name,a,b) in enumerate(spans, 1)]
    monkeypatch.setattr(svc, "retrieve_context", lambda _: original)
    facts = ["debug1: Connecting to github.com port 22.", "Verify that the fingerprint in the message you see matches [GitHub's public key fingerprint]"]
    assert sum(any(f in p.text for p in original) for f in facts) == 1
    preview = svc.answer(q)
    choices = [(i, [(next(p.source_id for p in preview.evidence if fact in p.text), fact)])
               for i, fact in enumerate(facts, 1)]
    result = svc.answer(q, provider(choices), web_lookup=lambda _: pytest.fail("Unnecessary search"))
    assert result.status == "supported"
    assert all(docs[c.doc_id]["content"][c.start:c.end] == c.quote for c in result.citations)


@pytest.fixture
def service(monkeypatch):
    svc = InteractiveQA()
    text = "Use the --title flag to set a title. This collection contains eight public articles."
    doc = dict(doc_id="demo", title="Demo", revision="1", source_url="https://docs.github.com/en/demo", content=text)
    monkeypatch.setattr(svc, "retrieve_context", lambda _: [passage(doc, 0, len(text))])
    monkeypatch.setattr(svc, "articles", SimpleNamespace(expand=lambda parts, hits: hits))
    return svc


@pytest.mark.parametrize("mode", ["default", "irrelevant", "invented", "verified", "unavailable"])
def test_only_missing_part_can_be_resolved_online(service, mode):
    q = "How do I set a title, and which flag selects the key type?"
    first = [(1, [("S1", "Use the --title flag to set a title.")]), (2, [])]
    quote = "Use the --type flag to select the key type." if mode == "verified" else "A new key can have a descriptive title."
    lookups = []
    def web(part):
        lookups.append(part)
        return OnlineEvidence(status="unavailable" if mode == "unavailable" else "found", message="Official lookup",
            url="https://docs.github.com/en/keys", checked_at="2026-12-02T03:00:00+00:00", quote=quote)
    second = [(2, [] if mode == "irrelevant" else [("S1", quote if mode == "verified" else "Invented")])]
    turns = [first] if mode in {"default","unavailable"} else [first, second]
    result = service.answer(q, provider(*turns), web_lookup=web, verify_web=mode != "default")
    assert lookups == ["which flag selects the key type?"]
    assert result.parts[0].status == "supported"
    assert result.status == ("supported" if mode == "verified" else "insufficient")
    assert result.online_verified_quote == (quote if mode == "verified" else None)
    assert (result.online_review_issue == "INVALID_CITATION") == (mode == "invented")
    assert "Invented" not in result.answer_text
    trace = result.measurement
    assert len(trace.calls) == (2 if mode in {"verified", "invented", "irrelevant"} else 1)
    assert trace.model_cost_usd is None
    assert all(call.model_id == "scripted" and call.usage is None for call in trace.calls)
    assert 0 <= trace.stages_ms["generation_and_validation"] <= trace.elapsed_ms


def test_trace_preserves_usage_on_invalid_generation_and_omits_payload(service):
    from enterprise_agent.llm import TokenUsage

    usage = TokenUsage(prompt_tokens=12, completion_tokens=3, prompt_cache_hit_tokens=7,
                       prompt_cache_miss_tokens=5)
    client = FakeLLM([ModelResponse(model_id="test", finish_reason="stop", text="bad JSON", usage=usage)])
    result = service.answer("Which flag sets the title for Example123?", lambda: client)
    assert result.error_code == "INVALID_RESPONSE"
    assert result.measurement.calls[0].usage == usage
    assert "Example123" not in result.measurement.model_dump_json()


def test_trace_has_no_provider_spend_for_evidence_only(service):
    result = service.answer("Which flag sets a title?")
    assert result.status == "evidence_only"
    assert result.measurement.calls == []
    assert result.measurement.model_dump()["model_cost_usd"] == 0
    assert "article_expansion" in result.measurement.stages_ms


def test_duration_count_and_observation(service):
    q = "How many days is a key valid, and which fingerprint is currently loaded on my laptop?"
    result = service.answer(q, provider([(1, [("S1", "This collection contains eight public articles.")])]))
    assert [p.status for p in result.parts] == ["pending", "observation_required"]
    assert "eight" not in result.answer_text and "actual output" in result.answer_text
    def forbidden(*args):
        pytest.fail("Private observation reached an external service")
    assert service.answer("Which fingerprint is currently loaded on my laptop?", forbidden, web_lookup=forbidden).status == "insufficient"


def test_incomplete_model_coverage_rejected(service):
    assert service.answer("Which option adds a title, and which option sets a type?",
                          provider([(1, []), (1, [])])).error_code == "INVALID_RESPONSE"
    assert len(question_parts("How can I check the host and port?")) == 1
