"""Local English GitHub Docs QA demo. Start with streamlit run app.py."""

import argparse
import json
import sys
from pathlib import Path

import streamlit as st

from enterprise_agent.provider import live_client
from enterprise_agent.db.store import DEFAULT_DB
from enterprise_agent.rag.interactive_qa import InteractiveAnswer, InteractiveQA
from enterprise_agent.rag.fusion import STRATEGIES
from enterprise_agent.rag.index import INDEX_DIR, ROOT
from enterprise_agent.rag.online_docs import search_public_docs


@st.cache_resource
def service(strategy: str) -> InteractiveQA:
    return InteractiveQA(strategy=strategy)


def display(result: InteractiveAnswer) -> None:
    if result.error_code:
        st.error(f"{result.error_code} · {result.answer_text}")
    else:
        st.text(result.answer_text)
    if result.local_issue in {"INDEX_MISSING", "RETRIEVAL_FAILED"}:
        st.caption(f"Local retrieval issue · {result.local_issue}. Verify the selected local index.")
    if result.online:
        st.caption(f"Official lookup for part {result.online_part} · {result.online.message}")
        if result.online.status == "found":
            st.caption("Cited in the answer [W1]" if result.online_verified_quote else
                       "Related reading · this excerpt has not established the answer.")
            st.text(result.online.quote)
            st.link_button("Read the online source", result.online.url)
            if result.online.checked_at:
                st.caption(f"Source checked {result.online.checked_at}")
        if result.online_review_issue:
            st.caption(f"Official excerpt review · {result.online_review_issue}")
    for p in result.evidence:
        citations = [c for c in result.citations if c.source_id == p.source_id]
        with st.expander(f"[{p.source_id}] {p.section}", expanded=bool(citations)):
            if citations:
                for citation in citations:
                    st.text(citation.quote)
                    st.caption(f"Quoted characters {citation.start}–{citation.end} (end exclusive)")
            else:
                st.text(p.text)
            st.link_button("Read on GitHub Docs", p.url)
    st.caption(f"Trace {result.trace_id}" + (f" · {result.model_id}" if result.model_id else ""))
    with st.expander("Request measurements"):
        st.json(result.measurement.model_dump())


def main() -> None:
    st.set_page_config(page_title="Developer service desk", layout="centered")
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    options, _ = parser.parse_known_args(sys.argv[1:])
    live = options.live
    workspace = st.sidebar.radio("Workspace", ["GitHub Docs", "Service desk", "Recoverable workflow", "Document and screenshot search"])
    if workspace == "Document and screenshot search":
        from enterprise_agent.media_ui import show
        show()
        return
    if workspace == "Recoverable workflow":
        try:
            from enterprise_agent.workflow_ui import workflow_page
        except ImportError as exc:
            st.error(f"Install the graph extra to use this workspace ({exc.name} is unavailable).")
        else:
            workflow_page(options.db, live=live)
        return
    if workspace == "Service desk":
        from enterprise_agent.ticket_ui import service_desk
        st.title("Service desk")
        service_desk(options.db, live=live)
        return
    st.title("GitHub Docs desk")
    strategy = st.sidebar.selectbox("Retrieval strategy", STRATEGIES)
    try:
        manifest = json.loads((ROOT / INDEX_DIR / "manifest.json").read_text(encoding="utf-8"))
        st.sidebar.header("Local index")
        st.sidebar.text(f"{manifest['document_count']} articles · {manifest['chunk_count']} passages")
        st.sidebar.caption(f"Corpus snapshot {manifest['profile']['corpus_sha256'][:12]}")
    except (OSError, ValueError, KeyError, TypeError):
        st.sidebar.warning("Index manifest unavailable. Run build-index.")
    st.caption("Live generation sends public question parts and local passages to DeepSeek. An unresolved public part can trigger a GitHub Docs keyword search."
               if live else "Local evidence preview · Search the captured GitHub Docs passages.")
    verify_web = live and st.sidebar.checkbox("Allow one extra DeepSeek request to verify an official excerpt",
                                              value=False)
    history = st.session_state.setdefault("history", [])
    if st.sidebar.button("Clear conversation"):
        history.clear()
    question = st.chat_input("Ask about GitHub SSH or repository workflows", max_chars=4000)
    if question:
        config = ROOT / ".env"
        provider = (lambda: live_client(config if config.is_file() else None)) if live else None
        def lookup(unresolved: str):
            with st.spinner("The local evidence is insufficient. Checking for public documentation…"):
                return search_public_docs(unresolved)
        with st.spinner("Finding evidence…"):
            result = service(strategy).answer(question, provider, web_lookup=lookup if live else None,
                                              verify_web=verify_web)
        history.append((question, result, strategy))
        del history[:-8]
    for question, result, *method in history:
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant"):
            st.caption(f"Retrieval · {method[0] if method else 'dense'}")
            display(result)


if __name__ == "__main__":
    main()
