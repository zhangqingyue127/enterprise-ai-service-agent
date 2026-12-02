"""Request-local measurements. Trace fields contain no prompts, passages or credentials."""

from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter

from pydantic import Field, computed_field

from enterprise_agent.llm import Contract, TokenUsage


class CallMeasurement(Contract):
    elapsed_ms: float = 0
    model_id: str | None = None
    usage: TokenUsage | None = None


class RequestMeasurement(Contract):
    elapsed_ms: float = 0
    stages_ms: dict[str, float] = Field(default_factory=dict)
    calls: list[CallMeasurement] = Field(default_factory=list)

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        start = perf_counter()
        try:
            yield
        finally:
            self.stages_ms[name] = self.stages_ms.get(name, 0) + (perf_counter() - start) * 1000

    @computed_field
    @property
    def model_cost_usd(self) -> float | None:
        # A zero-call preview incurs zero provider spend. Billing is unknown otherwise.
        return None if self.calls else 0.0
