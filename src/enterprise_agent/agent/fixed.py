"""Small deterministic workflow used as the evaluation control for the agent."""

import re

from enterprise_agent.agent.tools import ToolRegistry


TICKET = re.compile(r"(?:show|find|get) ticket (SYN-\d{4})( and find its linked guidance)?[.?]?", re.I)
SUMMARY = re.compile(r"(Count tickets|Mean resolution hours) by (category|status|priority) from "
                     r"(\d{4}-\d{2}-\d{2}) to before (\d{4}-\d{2}-\d{2})[.?]?", re.I)


def run_fixed(question: str, tools: ToolRegistry) -> dict:
    events = []
    def call(name, args):
        result = tools.execute(name, args)
        events.append({"name": name, "args": args, "result": result.model_dump(mode="json")})
        return result

    text = question.strip()
    if match := TICKET.fullmatch(text):
        record = call("query_tickets", {"ticket_id": match[1].upper()})
        if record.ok:
            status = "COMPLETED" if record.data.rows else "INSUFFICIENT_EVIDENCE"
        else:
            status = "INSUFFICIENT_EVIDENCE" if record.error_code == "NOT_FOUND" else "ERROR"
        if match[2] and status == "COMPLETED":
            ticket = record.data.rows[0]
            status = "INSUFFICIENT_EVIDENCE"
            if ticket.doc_ids:
                found = call("search_knowledge", {"query": (ticket.resolution or ticket.title)[:500], "top_k": 5})
                if not found.ok:
                    status = "ERROR"
                elif any(p.doc_id in ticket.doc_ids for p in found.data.passages):
                    status = "COMPLETED"
    elif match := SUMMARY.fullmatch(text):
        result = call("analyze_tickets", {"group_by": match[2].lower(), "date_from": match[3], "date_to": match[4],
                      "metric": "count" if match[1].lower().startswith("count") else "mean_resolution_hours"})
        status = "COMPLETED" if result.ok else "ERROR"
    else:
        status = "UNSUPPORTED_REQUEST"
    return {"status": status, "events": events}
