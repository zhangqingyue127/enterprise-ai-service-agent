"""Model-visible inputs and validated tool outputs. Application identity stays outside them."""

from datetime import date
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from enterprise_agent.llm import Contract
from enterprise_agent.rag.context import Passage


Category = Literal["git", "ssh", "access", "python_env", "dependencies", "internal_policy", "other"]
Priority = Literal["P1", "P2", "P3", "P4"]
Status = Literal["open", "in_progress", "resolved", "closed"]
ID = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Day = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$"),
                AfterValidator(lambda value: date.fromisoformat(value).isoformat())]


class SearchKnowledge(Contract):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    category: Category | None = None
    top_k: int = Field(default=5, ge=1, le=10)


class DateWindow(Contract):
    date_from: Day | None = Field(default=None, description="Inclusive UTC creation date, YYYY-MM-DD.")
    date_to: Day | None = Field(default=None, description="Exclusive UTC creation date, YYYY-MM-DD.")

    @model_validator(mode="after")
    def check_window(self):
        if self.date_from and self.date_to:
            days = (date.fromisoformat(self.date_to) - date.fromisoformat(self.date_from)).days
            if not 1 <= days <= 366:
                raise ValueError("Choose a date range of 1 to 366 days.")
        return self


class QueryTickets(DateWindow):
    ticket_id: ID | None = None
    keyword: Title | None = None
    category: Category | None = None
    status: Status | None = None
    limit: int = Field(default=10, ge=1, le=50)


class AnalyzeTickets(DateWindow):
    group_by: Literal["category", "status", "priority"]
    metric: Literal["count", "mean_resolution_hours"]


class CreateTicketDraft(Contract):
    title: Title
    description: Description
    category: Category
    priority: Priority
    doc_ids: list[ID] = Field(default_factory=list, max_length=10)


class SearchResult(Contract):
    passages: list[Passage]
    retrieved_chunks: int
    truncated: bool


class TicketSummary(Contract):
    ticket_id: str
    title: str
    category: Category
    priority: Priority
    status: Status
    created_at: str
    resolved_at: str | None
    provenance: Literal["synthetic", "demo_user"]
    doc_ids: list[str]


class TicketRecord(TicketSummary):
    description: str
    resolution: str | None


class TicketMatches(Contract):
    rows: list[TicketRecord | TicketSummary]
    total_matched: int
    truncated: bool
    date_from: str | None
    date_to: str | None
    as_of_date: str


class Aggregate(Contract):
    matched: int
    value: float | int | None
    denominator: int
    missing: int


class Group(Aggregate):
    group: str


class Analysis(Contract):
    date_from: str
    date_to: str
    as_of_date: str
    group_by: str
    metric: str
    groups: list[Group]
    overall: Aggregate


class PendingDraft(Contract):
    action_id: str
    thread_id: str
    draft_hash: str
    state: Literal["pending"] = "pending"
    expires_at: str
    draft: CreateTicketDraft


class Outcome(Contract):
    ok: bool
    data: SearchResult | TicketMatches | Analysis | PendingDraft | None = None
    error_code: str | None = None
    message: str
    trace_id: str = Field(default_factory=lambda: uuid4().hex)


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
