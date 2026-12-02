"""Current-turn evidence that can be selected for a user-visible answer."""

from typing import Literal

from pydantic import Field, JsonValue

from enterprise_agent.agent.contracts import Analysis, SearchResult, TicketMatches
from enterprise_agent.llm import Contract


class Evidence(Contract):
    ref: str
    call_id: str
    kind: Literal["passage", "ticket", "matches", "statistic"]
    data: dict[str, JsonValue]


class Selection(Contract):
    ref: str
    quote: str | None = Field(default=None, min_length=1, max_length=1200)


class FinalSelection(Contract):
    status: Literal["supported", "insufficient"]
    selections: list[Selection] = Field(max_length=12)


class QuoteMismatch(ValueError):
    """The selected passage exists, but the quote is not a contiguous source span."""


def evidence_from(data, call_id: str, start: int) -> list[Evidence]:
    rows = []
    if isinstance(data, SearchResult):
        rows.extend(("passage", p.model_dump(exclude={"chunks", "source_id"})) for p in data.passages)
    elif isinstance(data, TicketMatches):
        rows.append(("matches", data.model_dump(exclude={"rows"})))
        rows.extend(("ticket", t.model_dump()) for t in data.rows)
    elif isinstance(data, Analysis):
        basis = data.model_dump(exclude={"overall", "groups"})
        rows.append(("statistic", {**basis, "group": "All tickets", **data.overall.model_dump()}))
        rows.extend(("statistic", {**basis, **g.model_dump()}) for g in data.groups)
    return [Evidence(ref=f"E{i}", call_id=call_id, kind=kind, data=row)
            for i, (kind, row) in enumerate(rows, start)]


def render_item(source: Evidence, quote: str | None = None) -> str:
    d = source.data
    if source.kind == "passage":
        if not quote or not quote.strip() or quote not in d["text"]:
            raise QuoteMismatch("The quote is absent from its passage.")
        line = f'{quote} ({d["url"]})'
    elif quote is not None:
        raise ValueError("Only a passage accepts a quote.")
    elif source.kind == "matches":
        noun = "ticket" if d["total_matched"] == 1 else "tickets"
        line = f'{d["total_matched"]} matching {noun}.'
        if d["truncated"]:
            line += " Only part of the result is listed."
    elif source.kind == "ticket":
        line = f'{d["ticket_id"]} ({d["provenance"]}, {d["status"]}, {d["priority"]}) · {d["title"]}.'
        if d.get("description"):
            line += " " + d["description"]
        if d.get("resolution"):
            line += " Recorded resolution: " + d["resolution"]
        if d["doc_ids"]:
            line += " Linked documents: " + ", ".join(d["doc_ids"])
    else:
        value = d["value"]
        if d["metric"] == "count":
            measure = f'{value} tickets'
        elif value is None:
            measure = "mean resolution time unavailable"
        else:
            measure = f'{value:.2f} hours mean resolution time'
        line = (f'{d["group"]} · {measure}. Denominator {d["denominator"]}, missing {d["missing"]}. '
                f'Created from {d["date_from"]} to {d["date_to"]} (exclusive), UTC.')
    return f"{line} [{source.ref}]"


def render_selection(raw: str, evidence: dict[str, Evidence]) -> tuple[FinalSelection, str]:
    final = FinalSelection.model_validate_json(raw)
    if final.status == "supported" and not final.selections:
        raise ValueError("A supported answer requires evidence.")
    lines = []
    if final.status == "insufficient":
        lines.append("Pending confirmation. I don't know the complete answer from the available evidence.")
    for selection in final.selections:
        source = evidence.get(selection.ref)
        if source is None:
            raise ValueError("Unknown evidence reference.")
        lines.append(render_item(source, selection.quote))
    return final, "\n".join(lines)


def partial_results(evidence: dict[str, Evidence]) -> str:
    """Give the caller a bounded preview even when no model turn remains to select facts."""
    lines = []
    for source in list(evidence.values())[:3]:
        d = source.data
        if source.kind == "passage":
            line = f'Retrieved {d["title"]} ({d["url"]}).'
        elif source.kind == "ticket":
            line = f'{d["ticket_id"]} · {d["title"]} ({d["status"]}).'
        else:
            lines.append(render_item(source))
            continue
        lines.append(f"{line} [{source.ref}]")
    return "\n".join(lines)
