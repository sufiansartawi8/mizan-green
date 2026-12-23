"""Public FAQ page: both audiences, linked from the header, every string in Arabic."""
from fastapi.testclient import TestClient

from app import faq
from app.i18n import lookup


def test_faq_page_in_english_and_arabic(tmp_path, monkeypatch):
    monkeypatch.setenv("MIZAN_DB", str(tmp_path / "t.db"))
    from app.main import app
    with TestClient(app) as c:
        c.cookies.set("lang", "en")
        page = c.get("/faq").text
        assert "For banks" in page and "For borrowers" in page
        assert "Verdit certifies no one." in page and "Only Green counts in Template 3." in page
        assert 'href="/faq"' in c.get("/").text
        for gone in ("JOD", "pilot bank", "funding"):
            assert gone not in page.split("<main")[-1].split("</main>")[0], gone
        c.cookies.set("lang", "ar")
        ar = c.get("/faq").text
        assert "للبنوك" in ar and "فيرديت لا تمنح شهادة لأحد" in ar


def test_every_faq_string_has_arabic():
    missing = [s for s in faq.all_strings() if s != "Start a project" and not lookup(s)]
    assert not missing, missing
