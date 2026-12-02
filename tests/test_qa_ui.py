from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from enterprise_agent.rag.answer import RAGService
from enterprise_agent.rag.context import build_context
from enterprise_agent.rag.interactive_qa import InteractiveQA
from enterprise_agent.rag import online_docs


def test_chat_search_rerun_and_clear(monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1", reason="Install the ui extra for AppTest").AppTest
    text = "Read the account name in the successful greeting."
    hit = dict(doc_id="doc", chunk_id="c1", title="Testing SSH", revision="1", section="Testing SSH",
               url="https://docs.github.com/en/example", rank=1, start=0, end=len(text), text=text)
    requests = []
    def retrieve(self, question):
        requests.append((question, self.strategy))
        return build_context([hit], len)
    monkeypatch.setattr(RAGService, "retrieve_context", retrieve)
    monkeypatch.setattr(InteractiveQA, "articles", SimpleNamespace(expand=lambda parts, hits: hits))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40).run()
    assert not app.exception and len(app.chat_input) == 1
    app.sidebar.selectbox[0].select("hybrid_rrf").run()
    app.chat_input[0].set_value("Which account?").run()
    assert not app.exception and len(app.chat_message) == 2
    assert any(t.value == text for t in app.text)
    app.sidebar.selectbox[0].select("bm25").run()
    assert requests == [("Which account?", "hybrid_rrf")]
    assert any(c.value == "Retrieval · hybrid_rrf" for c in app.caption)
    app.sidebar.button[0].click().run()
    assert not app.chat_message and not app.exception


def test_live_ui_displays_abstention_then_online_source_once(monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1", reason="Install the ui extra for AppTest").AppTest
    monkeypatch.setattr(sys, "argv", ["app.py", "--live"])
    monkeypatch.setattr(RAGService, "retrieve_context", lambda self, question: [])
    monkeypatch.setattr(InteractiveQA, "articles", SimpleNamespace(expand=lambda parts, hits: []))
    calls = []
    def lookup(question):
        calls.append(question)
        return online_docs.OnlineEvidence(status="found", message="Online evidence.",
            quote="Verified online sentence.", url="https://docs.github.com/en/example")
    monkeypatch.setattr(online_docs, "search_public_docs", lookup)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40).run()
    app.chat_input[0].set_value("Which cutoff date applies to an RSA key?").run()
    values = [widget.value for widget in app.text]
    assert not app.exception and next(i for i,v in enumerate(values) if "I don't know" in v) < values.index("Verified online sentence.")
    assert any(link.url == "https://docs.github.com/en/example" for link in app.get("link_button"))
    app.run()
    assert len(calls) == 1
