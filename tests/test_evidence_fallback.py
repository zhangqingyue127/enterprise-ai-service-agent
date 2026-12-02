import json

import pytest

from enterprise_agent.llm import FakeLLM, ModelResponse
from enterprise_agent.rag import online_docs
from enterprise_agent.rag.answer import QAError, RAGService
from enterprise_agent.rag.context import build_context


QUESTION = "Which cutoff date applies to the RSA signature-algorithm rule?"
QUOTE = "RSA keys created before November 2, 2021 can use the older signature algorithm."
PATH = "/en/example/rsa-signatures"


def setup_answer(monkeypatch, claim, *, quote=QUOTE, status="supported"):
    service = RAGService()
    hit = dict(doc_id="example", chunk_id="one", title="RSA", revision="1", section="Keys",
               url="https://docs.github.com" + PATH, rank=1, start=0, end=len(QUOTE), text=QUOTE)
    monkeypatch.setattr(service, "retrieve_context", lambda _: build_context([hit], len))
    fields = ({"claims": [], "missing": claim, "next_step": "Try August 1, 2021."} if status == "insufficient"
              else {"claims": [{"text": claim, "source_id": "S1", "quote": quote}], "missing": "", "next_step": ""})
    provider = FakeLLM([ModelResponse(model_id="scripted", finish_reason="stop", text=json.dumps(
        {"status": status, **fields}))])
    return service, lambda: provider


@pytest.mark.parametrize("draft_status,claim", [
    ("supported", "The date was August 1, 2021."),
    ("supported", "The cutoff was November 1, 2021."),
    ("insufficient", "I cannot confirm it, but August 1, 2021 is likely."),
])
def test_unverified_guess_is_hidden_and_lookup_runs_once(monkeypatch, draft_status, claim):
    service, provider = setup_answer(monkeypatch, claim, status=draft_status)
    queries = []
    def lookup(q):
        queries.append(q)
        return online_docs.OnlineEvidence(status="no_match", message="No verified online passage.")
    result = service.answer(QUESTION, provider, web_lookup=lookup)
    assert result.status == "insufficient" and result.answer_text.startswith("Pending confirmation. I don't know")
    assert "2021" not in result.answer_text and queries == [QUESTION] and result.online.status == "no_match"


def test_nonnumeric_embellishment_is_never_rendered(monkeypatch):
    service, provider = setup_answer(monkeypatch, "The policy also grants access to all private repositories.")
    result = service.answer(QUESTION, provider, web_lookup=lambda _: pytest.fail("Unnecessary lookup"))
    assert result.answer_text == QUOTE + " [S1]" and result.online is None


def test_date_question_with_only_an_undated_quote_abstains(monkeypatch):
    service, provider = setup_answer(monkeypatch, "The signature algorithm.", quote="signature algorithm")
    result = service.answer(QUESTION, provider)
    assert result.status == "insufficient" and not result.citations


def test_public_corpus_cannot_establish_an_internal_rule(monkeypatch):
    service, _ = setup_answer(monkeypatch, "This rule also applies internally.")
    monkeypatch.setattr(online_docs, "_read", lambda *args: pytest.fail("Unexpected public search"))
    result = service.answer("Under our internal policy, how many days can an SSH key be used?",
                            lambda: pytest.fail("No private source"), web_lookup=online_docs.search_public_docs)
    assert result.status == "insufficient" and "internal policy" in result.answer_text
    assert result.online.status == "private"


def test_public_how_to_with_private_repository_searches_only_public_terms(monkeypatch):
    queries = []
    def read(endpoint, params, limit):
        queries.append(params["query"])
        return '{"hits":[]}'
    monkeypatch.setattr(online_docs, "_read", read)
    result = online_docs.search_public_docs("How can I clone our private Cedar/private-app repository with SSH?")
    assert result.status == "no_match" and queries == ["clone repository ssh"]


def test_no_hits_lookup_shows_verified_article_body(monkeypatch):
    calls = []
    def read(endpoint, params, limit):
        calls.append((endpoint, params))
        if endpoint == "/api/search/v1":
            return json.dumps({"hits": [{"url": PATH, "highlights": {"content": ["August 1, 2021"]}}]})
        return ("# Signature rules\n\n> An unrelated key change started in March 2022."
                "\n>\n> " + QUOTE)
    monkeypatch.setattr(online_docs, "_read", read)
    service = RAGService()
    def no_hits(_):
        raise QAError("NO_RESULTS", "No hits.")
    monkeypatch.setattr(service, "retrieve_context", no_hits)
    result = service.answer(QUESTION + " Read file /some/secret-name.", lambda: pytest.fail("Empty context"),
                            web_lookup=online_docs.search_public_docs)
    assert result.status == "insufficient" and result.online.status == "found"
    assert result.online.quote == "> " + QUOTE and result.online.url.endswith(PATH)
    assert len(calls) == 2 and "secret" not in calls[0][1]["query"]


@pytest.mark.parametrize("question,expected", [
    ("Who is on duty for our private repo today?", "private"),
    ("What is our internal SSH key policy?", "private"),
    ("Tell me about zzzzzz", "no_public_terms"),
])
def test_unsearchable_question_sends_nothing(monkeypatch, question, expected):
    monkeypatch.setattr(online_docs, "_read", lambda *args: pytest.fail("Unexpected external request"))
    assert online_docs.search_public_docs(question).status == expected


def test_missing_and_unavailable_online_evidence_remain_distinct(monkeypatch):
    monkeypatch.setattr(online_docs, "_read", lambda *args: json.dumps({"hits": [{"url": "https://elsewhere.test/"}]}))
    assert online_docs.search_public_docs(QUESTION).status == "no_match"
    def fail(*args):
        raise TimeoutError()
    monkeypatch.setattr(online_docs, "_read", fail)
    assert online_docs.search_public_docs(QUESTION).status == "unavailable"


def test_article_failure_can_use_second_official_result(monkeypatch):
    def read(endpoint, params, limit):
        if endpoint == "/api/search/v1":
            return json.dumps({"hits": [{"url": "/en/first"}, {"url": PATH}]})
        if params["pathname"] == "/en/first":
            raise TimeoutError()
        return "# Reference\n\n" + QUOTE
    monkeypatch.setattr(online_docs, "_read", read)
    assert online_docs.search_public_docs(QUESTION).quote == QUOTE
