import pytest

from enterprise_agent.rag.bilingual import ROOT
from enterprise_agent.rag.media import check_size, screenshot_search, search_regions


def test_input_boundaries():
    with pytest.raises(ValueError):
        check_size(b"")
    with pytest.raises(ValueError):
        check_size(b"x" * (10 * 1024 * 1024 + 1))


def test_pdf_row_keeps_its_own_units_and_bbox():
    pytest.importorskip("pdfplumber")
    from pdfplumber import open as open_pdf
    from enterprise_agent.rag.media import regions

    with open_pdf(ROOT / "data/media/support-profiles.pdf") as pdf:
        page = pdf.pages[0]
        rows = regions(page, "structure")
        result = search_regions({"pages":[{"page":1, "regions":rows}], "sha256":"fixture"},
                                "Gateway retry delay cache limit", 1)[0]
        assert result["kind"] == "table_row"
        assert "35 seconds" in result["text"] and "192 MiB" in result["text"]
        assert 0 <= result["bbox"][0] < result["bbox"][2] <= page.width


def test_fragmented_error_is_reassembled_before_search(monkeypatch):
    pytest.importorskip("PIL")
    from enterprise_agent.rag import media

    boxes = [{"text":t,"bbox":[x,10,x+10,24]} for x,t in enumerate(["error:", "remote", "exists"])]
    monkeypatch.setattr(media, "ocr_lines", lambda _: boxes)
    class Search:
        def search(self, query):
            assert query == "error: remote exists"
            return {"passages":[]}
    class Visual:
        def describe(self, image, prompt):
            return "Unrelated visual interpretation"
    result = screenshot_search((ROOT / "data/media/remote-error.png").read_bytes(), "", Search(), vision=Visual())
    assert result["rows"] == ["error: remote exists"]
    assert result["visual_observation"] == "Unrelated visual interpretation"


def test_uploaded_screenshot_reaches_human_approval(registry, monkeypatch):
    import sys
    from enterprise_agent.db.store import connection

    app_test = pytest.importorskip("streamlit.testing.v1").AppTest
    pytest.importorskip("rapidocr_onnxruntime")
    monkeypatch.setattr(sys, "argv", ["app.py", "--db", str(registry.db_path)])
    app = app_test.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    app.sidebar.radio[0].set_value("Document and screenshot search").run()
    next(r for r in app.radio if r.label == "Search").set_value("Screenshot diagnosis").run()
    app.file_uploader[0].upload("error.png", (ROOT / "data/media/remote-error.png").read_bytes(), "image/png")

    def click(label):
        next(button for button in app.button if button.label == label).click().run()
        assert not app.exception

    click("Search evidence")
    click("Copy incident details to the ticket form")
    app.sidebar.radio[0].set_value("Service desk").run()
    assert "Screenshot SHA-256" in app.text_area[0].value
    click("Prepare draft")
    with connection(registry.db_path, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM tickets WHERE provenance='demo_user'").fetchone()[0] == 0
    click("Approve and create ticket")
    app.run()
    with connection(registry.db_path, readonly=True) as db:
        assert db.execute("SELECT count(*) FROM tickets WHERE provenance='demo_user'").fetchone()[0] == 1
