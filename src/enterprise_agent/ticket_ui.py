"""Streamlit service-desk controls. Only explicit button events submit decisions."""

import sqlite3
from pathlib import Path
from typing import get_args
from uuid import uuid4

import streamlit as st

from enterprise_agent.agent.contracts import Category, PendingDraft, Priority, ToolError
from enterprise_agent.agent.loop import NativeAgent
from enterprise_agent.agent.tools import ToolRegistry
from enterprise_agent.db.approval import Decision, TicketReview, decide_ticket, review_ticket
from enterprise_agent.db.store import ROOT
from enterprise_agent.provider import ProviderError, live_client


def draft_details(current: TicketReview) -> None:
    st.subheader("Review ticket draft")
    st.text(current.operation)
    st.caption("Destination")
    st.text(current.destination)
    st.json(current.draft.model_dump())
    st.text(f"Thread: {current.thread_id}\nAction: {current.action_id}\nDraft hash: {current.draft_hash}\nExpires (UTC): {current.expires_at}")


def decision_buttons(current: TicketReview) -> Decision | None:
    st.info("Pending your decision. To change a field, reject this draft and prepare a new one.")
    approve, reject = st.columns(2)
    key = f"{current.action_id}-{current.draft_hash}"
    if approve.button("Approve and create ticket", key="approve-" + key):
        return "approve"
    if reject.button("Reject draft", key="reject-" + key):
        return "reject"
    return None


def show_review(path: Path, thread: str, pending: PendingDraft) -> None:
    current = review_ticket(path, thread, pending.action_id)
    if current.draft_hash != pending.draft_hash:
        raise ToolError("STALE_DRAFT", "The stored version differs from the draft shown to this session.")
    draft_details(current)
    if current.state == "pending":
        if decision := decision_buttons(current):
            decide_ticket(path, thread, pending.action_id, pending.draft_hash, decision)
            st.rerun()
    else:
        if current.state == "committed":
            st.success(f"Ticket created: {current.ticket_id}")
        elif current.state == "rejected":
            st.info("Draft rejected. No ticket was created.")
        else:
            st.warning("Draft expired. Prepare a new draft to continue.")
        if st.button("Start another request"):
            del st.session_state["ticket_pending"]
            st.session_state.pop("agent_answer", None)
            st.rerun()


def draft_fields() -> dict | None:
    prefill = st.session_state.get("media_ticket_prefill", {})
    with st.form("prepare-ticket"):
        title = st.text_input("Ticket title", value=prefill.get("title", ""), max_chars=120)
        description = st.text_area("Description", value=prefill.get("description", ""), max_chars=2000)
        category = st.selectbox("Category", get_args(Category))
        priority = st.selectbox("Priority", get_args(Priority), index=2)
        links = st.text_input("Linked document IDs (optional, comma-separated)")
        submitted = st.form_submit_button("Prepare draft")
    if submitted:
        return {"title": title, "description": description, "category": category, "priority": priority,
                "doc_ids": [doc.strip() for doc in links.split(",") if doc.strip()]}
    return None


def show_draft_form(registry: ToolRegistry, thread: str) -> None:
    if args := draft_fields():
        result = registry.execute("create_ticket_draft", args, thread_id=thread, request_id=uuid4().hex)
        if isinstance(result.data, PendingDraft) and result.ok:
            st.session_state.pop("media_ticket_prefill", None)
            st.session_state["ticket_pending"] = result.data
            st.rerun()
        st.error(f"{result.error_code} · {result.message}")


def service_desk(path: Path, *, live: bool) -> None:
    thread = st.session_state.setdefault("ticket_thread", uuid4().hex)
    try:
        if pending := st.session_state.get("ticket_pending"):
            show_review(path, thread, pending)
            return
        registry = ToolRegistry(path)
        if not live or st.radio("Request type", ["Prepare a draft", "Ask the agent"]) == "Prepare a draft":
            show_draft_form(registry, thread)
            return
        st.caption("Submitting a question can send the question and tool results to DeepSeek in up to four billable requests.")
        allow_draft = st.checkbox("Allow this request to prepare a ticket draft")
        if question := st.chat_input("Ask the service desk", max_chars=4000):
            config = ROOT / ".env"
            client = live_client(config if config.is_file() else None)
            with st.spinner("Checking service-desk evidence…"):
                run = NativeAgent(client, registry).run(question, thread_id=thread, allow_draft=allow_draft)
            st.session_state["agent_answer"] = run
            if run.pending:
                st.session_state["ticket_pending"] = run.pending
                st.rerun()
        if run := st.session_state.get("agent_answer"):
            st.text(run.answer)
            st.caption(f"{run.status} · {run.stop_reason}")
            with st.expander("Tool calls"):
                st.json([event.model_dump() for event in run.tool_events])
    except (ToolError, ProviderError) as exc:
        st.error(f"{exc.code} · {exc}")
    except sqlite3.Error as exc:
        st.error(f"Database error · {exc}")
