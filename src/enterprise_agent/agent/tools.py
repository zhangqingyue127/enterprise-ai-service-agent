"""The four operations exposed to a future tool-calling model and the local CLI."""

import sqlite3
from pathlib import Path

from pydantic import ValidationError

from enterprise_agent.agent.contracts import (
    AnalyzeTickets, CreateTicketDraft, Outcome, QueryTickets, SearchKnowledge, SearchResult, ToolError,
)
from enterprise_agent.db.repository import analyze_tickets, prepare_ticket, query_tickets
from enterprise_agent.db.store import DEFAULT_DB
from enterprise_agent.llm import ToolDefinition
from enterprise_agent.rag.answer import QAError, RAGService
from enterprise_agent.rag.context import build_context


TOOLS = {
    "search_knowledge": (SearchKnowledge, "Retrieve English GitHub Docs evidence. The optional category filters articles "
                        "before ranking. A ticket and its linked article may have different categories. "
                        "Omit the filter when the article category is unknown."),
    "query_tickets": (QueryTickets, "Look up an exact ticket or search titles and descriptions with optional filters."),
    "analyze_tickets": (AnalyzeTickets, "Group tickets created in a UTC date window. Means include only known resolution durations."),
    "create_ticket_draft": (CreateTicketDraft, "Prepare a draft for human approval. Returns a pending action."),
}


def definitions() -> list[ToolDefinition]:
    return [ToolDefinition(name=name, description=description, parameters=schema.model_json_schema())
            for name, (schema, description) in TOOLS.items()]


class ToolRegistry:
    def __init__(self, db_path: Path = DEFAULT_DB, rag: RAGService | None = None):
        self.db_path = db_path
        self.rag = rag if rag is not None else RAGService()

    def search_knowledge(self, args: SearchKnowledge) -> SearchResult:
        try:
            hits = self.rag.retrieve_hits(args.query, args.top_k, args.category)
            passages = build_context(hits, lambda text: len(self.rag.encoder.offsets(text)))
        except QAError:
            raise
        except Exception as exc:
            raise ToolError("RETRIEVAL_FAILED", f"Local retrieval failed ({type(exc).__name__}). Check the model and index.") from exc
        return SearchResult(passages=passages, retrieved_chunks=len(hits),
                            truncated=sum(len(p.chunks) for p in passages) < len(hits))

    def execute(self, name: str, arguments: object, *, thread_id: str | None = None,
                request_id: str | None = None) -> Outcome:
        entry = TOOLS.get(name)
        if entry is None:
            return Outcome(ok=False, error_code="UNKNOWN_TOOL", message="This tool is not registered.")
        try:
            args = entry[0].model_validate(arguments)
        except ValidationError as exc:
            errors = exc.errors(include_input=False, include_context=False, include_url=False)
            known = entry[0].model_fields
            field = next((str(e["loc"][0]) for e in errors if e["loc"] and e["loc"][0] in known), "arguments")
            return Outcome(ok=False, error_code="INVALID_ARGUMENTS", message=f"Invalid {field}. Check the tool schema.")
        try:
            if isinstance(args, SearchKnowledge):
                data = self.search_knowledge(args)
            elif isinstance(args, QueryTickets):
                data = query_tickets(self.db_path, args)
            elif isinstance(args, AnalyzeTickets):
                data = analyze_tickets(self.db_path, args)
            else:
                data = prepare_ticket(self.db_path, args, thread_id, request_id)
        except (ToolError, QAError) as exc:
            return Outcome(ok=False, error_code=exc.code, message=str(exc))
        except sqlite3.Error as exc:
            return Outcome(ok=False, error_code="DB_ERROR", message=f"SQLite operation failed ({exc.sqlite_errorname}).")
        return Outcome(ok=True, data=data, message="Draft awaits human approval." if isinstance(args, CreateTicketDraft) else "OK")
