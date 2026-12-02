import json

import pytest

from enterprise_agent.cli import main
from enterprise_agent.llm import FakeLLM, ModelResponse, TokenUsage
from enterprise_agent.provider import ProviderError
from enterprise_agent.rag.answer import Draft, QAError, RAGService, resolve
from enterprise_agent.rag.context import build_context, prompt_context


BODY = "The greeting names the authenticated account. Check the username after Hi."


def hit(start=0, end=len(BODY), rank=1):
    return dict(doc_id="article", chunk_id=f"chunk-{rank}", revision="rev", title="SSH",
                section="SSH", url="https://docs.github.com/en/example", start=start, end=end,
                rank=rank, text=BODY[start:end])


def draft(source="S1", quote="the authenticated account", **overrides):
    return {"status":"supported", "claims":[{"text":"The greeting identifies the account.",
            "source_id":source, "quote":quote}], "missing":"", "next_step":"", **overrides}


@pytest.fixture
def service(monkeypatch):
    service = RAGService()
    evidence = build_context([hit(4, len(BODY), 2), hit(0, 20, 1)], len)
    monkeypatch.setattr(service, "retrieve_context", lambda question: evidence)
    return service


def scripted(payload, finish="stop"):
    response = ModelResponse(model_id="scripted", finish_reason=finish, text=json.dumps(payload),
                             usage=TokenUsage(prompt_tokens=17))
    return lambda: FakeLLM([response])


def test_merges_transitive_overlaps_without_duplicate_text_and_keeps_rank():
    passages = build_context([hit(0, 24, 3), hit(37, len(BODY), 1), hit(18, 40, 2)], len)
    assert len(passages) == 1 and passages[0].text == BODY
    assert {c.rank for c in passages[0].chunks} == {1, 2, 3}
    other = dict(hit(0, 10, 2), doc_id="another")
    budget = len(prompt_context(build_context([hit()], len)))
    selected = build_context([other, hit()], len, budget)
    assert [p.doc_id for p in selected] == ["article"]
    assert build_context([hit()], len, 1) == []


def test_corrupted_overlap_and_external_source_are_rejected():
    with pytest.raises(ValueError, match="disagree"):
        build_context([hit(0, 12), dict(hit(10, 20, 2), text="X"*10)], len)
    with pytest.raises(ValueError, match="unexpected citation URL"):
        build_context([dict(hit(), url="https://example.org/")], len)


def test_supported_claim_maps_to_exact_source_offsets(service):
    r = service.answer("Which account?", scripted(draft()))
    assert r.status == "supported" and "[S1]" in r.answer_text
    c, = r.citations
    assert c.url == hit()["url"] and BODY[c.start:c.end] == c.quote
    assert set(c.chunk_ids) == {"chunk-1", "chunk-2"}
    assert r.usage.prompt_tokens == 17 and r.model_id == "scripted"


def test_displayed_link_label_resolves_to_original_markdown_interval():
    text = "A maintainer must help.\nChoose a [different default](/en/docs/default) for the project."
    prefix = "Introduction.\n"
    span = dict(hit(), text=text, start=len(prefix), end=len(prefix + text))
    evidence = build_context([span], len)
    quote = "must help.\nChoose a different default for the project."
    _, citations = resolve(Draft.model_validate(draft(quote=quote)), evidence, lambda _: prefix + text)
    citation, = citations
    assert citation.quote == (prefix + text)[citation.start:citation.end]
    assert citation.quote == quote.replace("different default", "[different default](/en/docs/default)")
    assert citation.url == span["url"] and citation.chunk_ids == [span["chunk_id"]]


@pytest.mark.parametrize("prefix,body,quote", [
    ("", "Open [the guide](/en/docs/help).", "Delete the guide."),
    ("", "Open [the guide](https://elsewhere.invalid).", "Open the guide."),
    ("```markdown\n", "Open [the guide](/en/docs/help).", "Open the guide."),
    ("", "Type `Open [the guide](/en/docs/help).`", "Open the guide."),
    ("", "Open [the guide](/en/a). Open [the guide](/en/b).", "Open the guide."),
])
def test_link_label_check_rejects_other_wording_code_and_ambiguity(prefix, body, quote):
    span = dict(hit(), text=body, start=len(prefix), end=len(prefix + body))
    with pytest.raises(QAError, match="quote absent"):
        resolve(Draft.model_validate(draft(quote=quote)), build_context([span], len), lambda _: prefix + body)


@pytest.mark.parametrize("payload,code", [
    (draft("S999"), "INVALID_CITATION"), (draft(quote="invented evidence"), "INVALID_CITATION"),
    (draft(claims=[]), "INVALID_RESPONSE"), (draft(missing="unknown"), "INVALID_RESPONSE"),
    (draft(claims=[{"text":"Read [S999]","source_id":"S1","quote":"Hi"}]), "INVALID_RESPONSE"),
    (draft(status="insufficient", missing="No setting."), "INVALID_RESPONSE"),
])
def test_invalid_outputs_never_display_a_partial_or_fabricated_answer(service, payload, code):
    r = service.answer("Which account?", scripted(payload))
    assert r.status == "error" and r.error_code == code and not r.citations


def test_pending_answer_preserves_gap_then_action_and_optional_partial_support(service):
    payload = draft(status="insufficient", missing="The policy period is missing.", next_step="Ask its owner.")
    r = service.answer("What period?", scripted(payload))
    assert r.status == "insufficient"
    assert r.answer_text.startswith("Pending confirmation. I don't know") and "the authenticated account" in r.answer_text
    assert len(r.citations) == 1
    assert service.answer("What period?", scripted(dict(payload, claims=[]))).citations == []


def test_provider_off_timeout_and_truncation_remain_distinct(service):
    assert service.answer("Question").status == "evidence_only"
    def timeout():
        raise ProviderError("PROVIDER_TIMEOUT", "Timed out.")
    assert service.answer("Question", timeout).error_code == "PROVIDER_TIMEOUT"
    assert service.answer("Question", scripted(draft(), finish="length")).error_code == "INVALID_RESPONSE"


def test_retrieval_failure_precedes_any_provider_request(tmp_path):
    r = RAGService(tmp_path).answer("Question", lambda: pytest.fail("Must not call provider"))
    assert r.error_code == "INDEX_MISSING"
    assert RAGService(tmp_path).answer("  ").error_code == "INVALID_QUERY"


def test_empty_result_is_a_retrieval_state(service, monkeypatch):
    def empty(question):
        raise QAError("NO_RESULTS", "No hits.")
    monkeypatch.setattr(service, "retrieve_context", empty)
    result = service.answer("Question", lambda: pytest.fail("Must not call provider"))
    assert result.status == "insufficient" and "I don't know" in result.answer_text
    assert service.answer("Question").error_code == "NO_RESULTS"


def test_cli_evidence_preview_and_invalid_query(monkeypatch, capsys):
    from enterprise_agent.rag.interactive_qa import InteractiveQA
    from types import SimpleNamespace
    monkeypatch.setattr(InteractiveQA, "articles", SimpleNamespace(expand=lambda parts, hits: hits))
    monkeypatch.setattr(RAGService, "retrieve_context", lambda self, q: build_context([hit()], len))
    assert main(["ask","--question","Which account?"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "evidence_only"
    assert main(["ask","--question"," "]) == 1
    assert json.loads(capsys.readouterr().out)["error_code"] == "INVALID_QUERY"


PROFILE_QUESTION = "The command printed some output. How can I check that I am using the intended profile?"
PROFILE_EXAMPLE = {"status": "supported", "template": "Active profile: PROFILE", "field": "PROFILE",
                   "source_id": "S1", "expected": "team-west", "observed": "team-east", "claims": []}


@pytest.fixture
def profile_service(monkeypatch):
    text = "After connecting, inspect the line Active profile: PROFILE to identify the active profile."
    evidence = build_context([dict(hit(), text=text, end=len(text))], len)
    service = RAGService()
    monkeypatch.setattr(service, "retrieve_context", lambda _: evidence)
    return service


def test_identity_example_compares_whole_values_and_cites_only_the_source_template(profile_service):
    result = profile_service.answer(PROFILE_QUESTION, scripted(PROFILE_EXAMPLE))
    assert result.status == "supported"
    assert 'If you see "Active profile: team-east", the actual profile is "team-east"' in result.answer_text
    assert 'does not match "team-west"' in result.answer_text
    citation, = result.citations
    source, = result.evidence
    assert source.text[citation.start:citation.end] == citation.quote == "Active profile: PROFILE"


def test_wrap_after_identifier_shows_complete_prefix_and_keeps_original_quote(monkeypatch):
    source_line = "Welcome USER_NAME! Your session will"
    passage = build_context([dict(hit(), text=source_line, end=len(source_line))], len)
    service = RAGService()
    monkeypatch.setattr(service, "retrieve_context", lambda _: passage)
    example = {**PROFILE_EXAMPLE, "template": source_line, "field": "USER_NAME"}
    result = service.answer("How can I tell which user signed in from the output?", scripted(example))
    assert result.status == "supported" and '"Welcome team-east!"' in result.answer_text
    assert "Your session" not in result.answer_text and result.citations[0].quote == source_line


@pytest.mark.parametrize("change", [
    {"observed": "PROFILE"}, {"expected": "profile"}, {"observed": "Team-West"},
    {"expected": "your_username"}, {"observed": "actual-account"}, {"observed": "OBSERVED"},
    {"observed": "your username"}, {"observed": "<your_account>"}, {"template": "PROFILE"},
    {"template": "Active profile: PROFILE PROFILE"}, {"field": "USER_ID"},
    {"template": "Active profile:\nPROFILE"}, {"template": "Active profile: MYPROFILE"},
])
def test_identity_example_rejects_unusable_comparison(profile_service, change):
    result = profile_service.answer(PROFILE_QUESTION, scripted({**PROFILE_EXAMPLE, **change}))
    assert result.error_code == "INVALID_RESPONSE" and not result.citations


@pytest.mark.parametrize("change", [{"source_id": "S42"}, {"template": "Selected profile: PROFILE"}])
def test_identity_example_rejects_unknown_source_and_made_up_output(profile_service, change):
    result = profile_service.answer(PROFILE_QUESTION, scripted({**PROFILE_EXAMPLE, **change}))
    assert result.error_code == "INVALID_CITATION" and not result.citations


def test_sourced_free_text_cannot_bypass_example_requirement(profile_service):
    old_style = draft(quote="Active profile: PROFILE")
    assert profile_service.answer(PROFILE_QUESTION, scripted(old_style)).error_code == "INVALID_RESPONSE"
    assert profile_service.answer("How do I create a profile?", scripted(old_style)).status == "supported"
    insufficient = draft(status="insufficient", claims=[], missing="The private setting is unknown.",
                         next_step="Check the profile configuration.")
    assert profile_service.answer(PROFILE_QUESTION, scripted(insufficient)).status == "insufficient"
