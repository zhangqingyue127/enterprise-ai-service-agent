"""Read-only document and screenshot workspace."""

import subprocess

import streamlit as st

from enterprise_agent.rag.bilingual import BilingualSearch, ROOT, STRATEGIES
from enterprise_agent.rag.media import parse_pdf, screenshot_search, search_regions
from enterprise_agent.rag.page_search import PageSearch


@st.cache_resource(max_entries=1)
def bilingual_service(strategy: str):
    return BilingualSearch(strategy=strategy)


@st.cache_resource
def visual_service():
    from enterprise_agent.rag.local_vision import LocalVision
    return LocalVision()


@st.cache_resource(max_entries=1)
def demo_pages(use_vision: bool):
    return PageSearch(sorted((ROOT / "data/media").glob("*.pdf")), vision=visual_service() if use_vision else None)


def show() -> None:
    st.title("Document and screenshot search")
    mode = st.radio("Search", ["PDF regions", "Screenshot diagnosis", "Find a reference page"])
    accept = ["pdf"] if mode == "PDF regions" else ["png", "jpg", "jpeg"]
    upload = st.file_uploader("Source file (up to 10 MiB)", type=accept, key=f"media-{mode}")
    question = st.text_input("Question", max_chars=1600, key=f"question-{mode}")
    strategy = st.selectbox("Documentation retriever", STRATEGIES) if mode == "Screenshot diagnosis" else ""
    use_vision = mode != "PDF regions" and st.checkbox(
        "Use the local visual language model", value=False,
        help="CPU inference can take several minutes. Generating a cited answer has a separate 12-minute decoding budget.",
    )
    language = st.selectbox("Answer language", ["English", "Chinese"]) if use_vision and mode == "Screenshot diagnosis" else None
    key = (mode, upload.file_id if upload else None, question, strategy, use_vision, language)
    if st.button("Search evidence"):
        st.session_state.pop("media_result", None)
        try:
            if upload and upload.size > 10 * 1024 * 1024:
                raise ValueError("The file exceeds 10 MiB.")
            data = upload.getvalue() if upload else b""
            if mode == "PDF regions":
                result = {"passages": search_regions(parse_pdf(data), question)}
            elif mode == "Screenshot diagnosis":
                result = screenshot_search(data, question, bilingual_service(strategy),
                                           vision=visual_service() if use_vision else None)
                if language and result["passages"]:
                    result["reply"] = visual_service().answer(question or result["search_text"], result["passages"], language)
            else:
                result = {"pages": demo_pages(use_vision).search(question=question, image=data or None)}
            st.session_state["media_result"] = (key, result)
        except (ValueError, RuntimeError, KeyError, OSError, ImportError, subprocess.SubprocessError) as exc:
            st.error(str(exc))
    saved = st.session_state.get("media_result")
    if not saved or saved[0] != key:
        return
    result = saved[1]
    if "rows" in result:
        st.image(upload.getvalue(), caption="Submitted screenshot")
        st.text("\n".join(result["rows"]))
        if result.get("visual_observation"):
            st.caption("Local model observation")
            st.text(result["visual_observation"])
        if reply := result.get("reply"):
            if reply["answer"]:
                st.text(reply["answer"])
                st.text(reply["quote"])
                st.link_button("Read cited source", reply["source_url"])
            else:
                st.info(reply["reason"])
        if st.button("Copy incident details to the ticket form"):
            hit = next(iter(result.get("passages", [])), {})
            st.session_state["media_ticket_prefill"] = {
                "title":"Investigate reported Git diagnostic",
                "description":("Observed diagnostic:\n" + "\n".join(result["rows"])[:800] +
                               "\nCandidate documentation: " + hit.get("source_url", "") +
                               "\nScreenshot SHA-256: " + result["sha256"])[:2000]}
            st.success("Open Service desk to edit and review the draft.")
    for hit in result.get("passages", []):
        st.text(hit["text"])
        if "source_url" in hit:
            st.caption(f"{hit['language']} · characters {hit['start']}–{hit['end']} · {hit['doc_id']}")
            st.link_button(f"Open source article · result {hit['rank']}", hit["source_url"])
        else:
            st.caption(f"Page {hit['page']} · {hit['kind']} · box {[round(n, 1) for n in hit['bbox']]}")
    for hit in result.get("pages", []):
        st.write(f"{hit['file']} · page {hit['page']}")
        st.json(hit, expanded=False)
    if not result.get("passages") and not result.get("pages"):
        st.info("No matching evidence.")
