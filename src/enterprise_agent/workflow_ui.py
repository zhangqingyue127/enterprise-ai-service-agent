"""Local recovery UI, using the thread key shown when each workflow starts."""

import sqlite3
from pathlib import Path
from uuid import uuid4

import streamlit as st
from pydantic import ValidationError

from enterprise_agent.agent.contracts import CreateTicketDraft, ToolError
from enterprise_agent.agent.workflow import HumanEvent, open_workflow
from enterprise_agent.db.approval import review_ticket
from enterprise_agent.db.store import ROOT
from enterprise_agent.provider import ProviderError, live_client
from enterprise_agent.ticket_ui import decision_buttons, draft_details, draft_fields


def workflow_page(path: Path, *, live: bool) -> None:
    st.title("Recoverable workflow")
    config = ROOT / ".env"
    def provider():
        return live_client(config if config.is_file() else None)
    try:
        thread = st.session_state.get("workflow_thread")
        if not thread:
            modes = ["Prepare a draft", "Recover a thread", "Ask the agent" if live else "Look up a ticket"]
            mode = st.radio("Action", modes)
            if mode == "Recover a thread":
                with st.form("recover-thread"):
                    key = st.text_input("Saved thread ID", max_chars=128)
                    submitted = st.form_submit_button("Open thread")
                if submitted:
                    with open_workflow(path) as graph:
                        graph.inspect(key)
                    st.session_state["workflow_thread"] = key
                    st.rerun()
                return
            key = st.session_state.setdefault("workflow_new_key", uuid4().hex)
            st.caption("Recovery ID for this request")
            st.code(key, language=None)
            if mode == "Prepare a draft":
                if not (fields := draft_fields()):
                    return
                with open_workflow(path) as graph:
                    graph.start(key, draft=CreateTicketDraft.model_validate(fields))
            else:
                if live:
                    st.caption("A model-backed question can send up to four billable requests to DeepSeek.")
                permitted = live and st.checkbox("Allow a ticket draft")
                if not (question := st.chat_input("Ask the service desk" if live else "Enter a ticket ID, e.g. SYN-0003", max_chars=4000)):
                    return
                with open_workflow(path, client=provider() if live else None) as graph:
                    graph.start(key, question=question, allow_draft=permitted)
            st.session_state["workflow_thread"] = key
            del st.session_state["workflow_new_key"]
            st.rerun()
        st.caption("Save this thread ID to reopen the workflow after restarting.")
        st.code(thread, language=None)
        with open_workflow(path) as graph:
            view = graph.inspect(thread)
            run = view["run"]
            st.text(run["answer"])
            st.caption(f"{run['status']} · {' → '.join(view['nodes'])}")
            if view["interrupted"]:
                p = run["pending"]
                current = review_ticket(path, thread, p["action_id"])
                if p["draft_hash"] != current.draft_hash:
                    raise ToolError("STALE_DRAFT", "The stored draft differs from the checkpoint.")
                draft_details(current)
                if current.state == "pending":
                    if decision := decision_buttons(current):
                        graph.resume(HumanEvent(thread_id=thread, action_id=p["action_id"],
                                                draft_hash=p["draft_hash"], decision=decision))
                        st.rerun()
                elif st.button(f"Recover {current.state} outcome"):
                    graph.recover(thread)
                    st.rerun()
            elif view["next"]:
                if live:
                    st.caption("Continuing an unfinished question may use its remaining provider budget.")
                if st.button("Continue saved work"):
                    with open_workflow(path, client=provider() if live else None) as recovery:
                        recovery.recover(thread)
                    st.rerun()
            elif view["receipt"]:
                st.json(view["receipt"])
            if st.button("Close thread"):
                del st.session_state["workflow_thread"]
                st.rerun()
    except (ToolError, ProviderError) as exc:
        st.error(f"{exc.code} · {exc}")
    except (ValidationError, OSError, sqlite3.Error) as exc:
        st.error(str(exc))
