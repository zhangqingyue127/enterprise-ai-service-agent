import pytest

from enterprise_agent.agent.fixed import run_fixed
from scripts.evaluate_holdout import covers, label_case, metrics
from scripts.review_holdout_answers import SingleRequest
from enterprise_agent.llm import FakeLLM, ModelResponse, TextMessage
from enterprise_agent.provider import ProviderError
from enterprise_agent.rag.answer import SYSTEM_PROMPT


def test_alternative_source_occurrences_and_section_boundaries():
    docs = {"a": {"doc_id":"a","content":"same\nsame"}, "b":{"doc_id":"b","content":"other"}}
    case = {"case_id":"example","facts":[{"quotes":["same","other"]}]}
    refs, = label_case(case, docs)
    assert [(r["doc_id"], r["start"]) for r in refs] == [("a",0),("a",5),("b",0)]
    context = dict(doc_id="a",start=5,end=9,text="same")
    assert [covers(context,r) for r in refs] == [False,True,False]
    assert not covers({**context,"text":"else"},refs[1])
    with pytest.raises(ValueError, match="Missing frozen evidence"):
        label_case({"case_id":"bad","facts":[{"quotes":["missing"]}]},docs)


def test_failure_stays_in_positive_denominator_and_no_empty_credit():
    ok = dict(facts=["fact"],error=None,in_context=[True],fact_ranks=[2],doc_ranks={"a":1})
    failed = dict(facts=["fact"],error="failed",in_context=[False],fact_ranks=[None],doc_ranks={})
    negative = dict(facts=[],error=None,in_context=[],fact_ranks=[],doc_ranks={})
    result = metrics([ok, failed, negative])
    assert (result["complete"], result["positive"], result["facts"], result["failures"]) == (1,2,2,1)
    assert (result["macro_doc_recall"], result["evidence_mrr"]) == (0.5,0.25)


def test_fixed_baseline_declines_unsupported_compound_without_dispatch():
    assert run_fixed("Show ticket SYN-0001 and change its status", None) == {
        "status":"UNSUPPORTED_REQUEST", "events":[]}


def test_pilot_blocks_modified_prompts_and_repeated_dispatch():
    response = ModelResponse(model_id="test",text="{}",finish_reason="stop")
    guarded = SingleRequest(FakeLLM([response]), "question", [])
    system = TextMessage(role="system",content=SYSTEM_PROMPT)
    with pytest.raises(ProviderError):
        guarded.chat([system,TextMessage(role="user",content="different")])
    messages = [system,TextMessage(role="user",content=guarded.expected)]
    assert guarded.chat(messages) == response
    with pytest.raises(ProviderError):
        guarded.chat(messages)
    assert guarded.attempts == 1
