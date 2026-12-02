import sys
from pathlib import Path

import pytest

from enterprise_agent.db.store import connection
from enterprise_agent.llm import FakeLLM, ModelResponse, ToolCall


def desk(path, monkeypatch, *, live=False):
    app_test = pytest.importorskip("streamlit.testing.v1", reason="Install the ui extra for AppTest").AppTest
    monkeypatch.setattr(sys, "argv", ["app.py", "--db", str(path)] + (["--live"] if live else []))
    app = app_test.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40).run()
    return app.sidebar.radio[0].set_value("Service desk").run()


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


@pytest.mark.parametrize("button,state,expected_tickets", [
    ("Approve and create ticket", "committed", 1), ("Reject draft", "rejected", 0)])
def test_offline_form_preview_and_explicit_decision(registry, monkeypatch, button, state, expected_tickets):
    path = registry.db_path
    app = desk(path, monkeypatch)
    app.text_input[0].set_value("Review repository access")
    app.text_area[0].set_value("I cannot read the repository.")
    app.text_input[1].set_value("a")
    click(app, "Prepare draft")
    assert any(str(path.resolve()) == widget.value for widget in app.text)
    assert "Review repository access" in str(app.json[0].value)
    app.run()
    with connection(path, readonly=True) as db:
        assert tuple(db.execute("SELECT state,ticket_id FROM approvals").fetchone()) == ("pending", None)
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 4
    click(app, button)
    app.run()
    assert not any(widget.label == button for widget in app.button)
    with connection(path, readonly=True) as db:
        assert db.execute("SELECT state FROM approvals").fetchone()[0] == state
        assert db.execute("SELECT count(*) FROM tickets WHERE provenance='demo_user'").fetchone()[0] == expected_tickets


def test_agent_generated_draft_reaches_same_buttons(registry, monkeypatch):
    pytest.importorskip("streamlit", reason="Install the ui extra for AppTest")
    call = ToolCall(id="draft", name="create_ticket_draft", arguments={
        "title": "Cannot access Git", "description": "Please review access.", "category": "git", "priority": "P3"})
    fake = FakeLLM([ModelResponse(model_id="offline-script", finish_reason="tool_calls", tool_calls=(call,))])
    monkeypatch.setattr("enterprise_agent.ticket_ui.live_client", lambda config: fake)
    app = desk(registry.db_path, monkeypatch, live=True)
    next(r for r in app.radio if r.label == "Request type").set_value("Ask the agent").run()
    app.checkbox[0].check().run()
    app.chat_input[0].set_value("Prepare a ticket for Git access").run()
    assert not app.exception and "Cannot access Git" in str(app.json[0].value)
    click(app, "Reject draft")
    with connection(registry.db_path, readonly=True) as db:
        assert db.execute("SELECT state FROM approvals").fetchone()[0] == "rejected"
