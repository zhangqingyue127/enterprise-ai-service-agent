"""Estimate provider spend from observed usage and a supplied dated USD rate card."""

import argparse
import json
from decimal import Decimal
from pathlib import Path


def estimate(calls: list[dict], models: dict) -> Decimal | None:
    total = Decimal(0)
    for call in calls:
        usage = call.get("usage") or {}
        rates = models.get(call.get("model_id"))
        if rates is None:
            return None
        hit, miss = usage.get("prompt_cache_hit_tokens"), usage.get("prompt_cache_miss_tokens")
        prompt, output = usage.get("prompt_tokens"), usage.get("completion_tokens")
        prices = [Decimal(str(rates[k])) for k in ("cached_input", "input", "output")]
        if any(not p.is_finite() or p < 0 for p in prices):
            raise ValueError("Rates must be finite, nonnegative USD per million tokens")
        if output is None or prompt is None:
            return None
        if hit is None and miss is None and prices[0] == prices[1]:
            hit, miss = 0, prompt
        elif hit is None and miss is not None:
            hit = prompt - miss
        elif miss is None and hit is not None:
            miss = prompt - hit
        if hit is None or miss is None or min(hit, miss, output) < 0 or hit + miss != prompt:
            return None
        total += (hit * prices[0] + miss * prices[1] + output * prices[2]) / 1_000_000
    return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("answer", type=Path, help="CLI ask JSON")
    parser.add_argument("rate_card", type=Path, help="JSON with as_of, source and models")
    args = parser.parse_args()
    card = json.loads(args.rate_card.read_bytes())
    if not card.get("source") or not card.get("as_of"):
        parser.error("Supply the price source and as_of date")
    price = estimate(json.loads(args.answer.read_bytes())["measurement"]["calls"], card["models"])
    print(json.dumps({"estimated_provider_usd": str(price) if price is not None else None,
                      "as_of": card["as_of"], "source": card["source"]}))
