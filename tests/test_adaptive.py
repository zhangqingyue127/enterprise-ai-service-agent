from types import SimpleNamespace

import pytest

from enterprise_agent.rag.adaptive import AdaptiveManualSearch


def test_unknown_literal_stops_after_two_attempts():
    service = AdaptiveManualSearch()
    service.docs = {"git-status": {"content": "status --short", "source_url": "local"}}
    service.index = SimpleNamespace(search=lambda q, k: [{"doc_id": "git-status", "start": 0, "end": 14}])
    result = service.search("What does status --shorter do?")
    assert result["search_calls"] == 2 and result["passages"] == []
    assert result["parts"][0]["status"] == "insufficient"
    result = service.search("What does status --short do?")
    assert result["search_calls"] == 1 and result["parts"][0]["sources"] == [1]


def test_clarification_precedes_index_loading():
    service = AdaptiveManualSearch()
    assert service.search("Which branch is active on my machine?")["search_calls"] == 0
    assert "index" not in vars(service)
    with pytest.raises(ValueError):
        service.search("First? Second? Third?")
