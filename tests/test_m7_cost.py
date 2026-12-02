from decimal import Decimal

import pytest

from scripts.price_m7_trace import estimate


@pytest.mark.parametrize("usage,expected", [
    ({"prompt_tokens": 10, "prompt_cache_hit_tokens": 8, "completion_tokens": 5}, Decimal("0.000032")),
    ({"prompt_tokens": 10, "completion_tokens": 5}, None),
    ({"prompt_tokens": 10, "prompt_cache_hit_tokens": 9, "prompt_cache_miss_tokens": 2,
      "completion_tokens": 5}, None),
    (None, None),
])
def test_pricing_requires_complete_usage(usage, expected):
    rates = {"example": {"input": 2, "cached_input": 1, "output": 4}}
    assert estimate([{"model_id": "example", "usage": usage}], rates) == expected
    assert estimate([], rates) == 0
