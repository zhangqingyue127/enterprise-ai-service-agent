import sys
from pathlib import Path

import pytest

from enterprise_agent.db.store import connection


def test_fresh_ui_session_recovers_pending_draft_and_receipt(registry, monkeypatch):
    pytest.importorskip("langgraph.checkpoint.sqlite", reason="Install the graph extra")
    AppTest = pytest.importorskip("streamlit.testing.v1", reason="Install the ui extra for AppTest").AppTest
    monkeypatch.setattr(sys, "argv", ["app.py", "--db", str(registry.db_path)])

    def page():
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=60).run()
        return app.sidebar.radio[0].set_value("Recoverable workflow").run()

    def click(app, label):
        next(b for b in app.button if b.label == label).click().run()
        assert not app.exception

    def reopen(key):
        app = page()
        next(r for r in app.radio if r.label == "Action").set_value("Recover a thread").run()
        app.text_input[0].set_value(key)
        click(app, "Open thread")
        return app

    first = page()
    key = first.code[0].value
    first.text_input[0].set_value("Training incident")
    first.text_area[0].set_value("Please review access.")
    click(first, "Prepare draft")
    restored = reopen(key)
    assert "Training incident" in str(restored.json[0].value)
    with connection(registry.db_path, readonly=True) as db:
        assert db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 4
    click(restored, "Approve and create ticket")
    final = reopen(key)
    assert "committed" in str(final.json[0].value)
    assert all(b.label != "Approve and create ticket" for b in final.button)
    with connection(registry.db_path, readonly=True) as db:
        assert db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 5
