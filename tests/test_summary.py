"""The page to label from. Everyone in it is FAKE."""

from datetime import UTC, datetime

from labeling.summary import build_page
from loaders.add_researcher import add_researcher


def add(db, name, url="https://example.test/fake"):
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return add_researcher(db, name, "Fake Department", "https://example.test", now, profile_url=url)


def test_everyone_is_listed_by_last_name(db):
    add(db, "Ann Zfake")
    add(db, "Zed Afake")
    page = build_page(db)
    assert page.index("Zed Afake") < page.index("Ann Zfake")
    assert page.count("Few papers loaded.") == 2


def test_outside_text_cannot_become_html(db):
    add(db, "Zed <b>Fakeman</b>")
    page = build_page(db)
    assert "<b>" not in page
    assert "&lt;b&gt;Fakeman" in page
