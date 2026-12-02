import pytest


def test_lookup_rejects_invalid_input_offline():
    pytest.importorskip("fastapi")
    from pydantic import ValidationError
    from enterprise_agent.api import Lookup

    assert Lookup(question=" Git? ").model_dump() == {"question": "Git?", "compact": False}
    for payload in ({"question": " "}, {"question": "x" * 2001}, {"question": "Git?", "approve": True}):
        with pytest.raises(ValidationError):
            Lookup.model_validate(payload)
