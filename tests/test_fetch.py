"""Saving API answers. Every answer here is FAKE."""

import io
import json
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta

import pytest

from loaders.fetch import FetchError, data_dir, fetch_json, remove_emails
from loaders.sources import save_source

URL = "https://api.example.com/things"


@pytest.fixture
def api(monkeypatch, tmp_path):
    """A fake API that records what it was asked."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    requests = []

    def answer(request, timeout):
        requests.append(request)
        return io.BytesIO(json.dumps({"n": len(requests), "piEmail": "a@fake.edu"}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", answer)
    return requests


def test_asks_once_and_then_uses_the_copy(api):
    first = fetch_json("fake", URL, {"q": "drones"})
    second = fetch_json("fake", URL, {"q": "drones"})
    assert len(api) == 1
    assert (first.from_copy, second.from_copy) == (False, True)
    assert second.data == first.data == {"n": 1}
    assert second.fetched_at == first.fetched_at
    assert fetch_json("fake", URL, {"q": "drones"}, refresh=True).data == {"n": 2}


def test_different_questions_have_different_copies(api):
    fetch_json("fake", URL, body={"page": 1})
    fetch_json("fake", URL, body={"page": 2})
    assert len(api) == 2
    assert api[0].get_method() == "POST"


def test_a_secret_is_sent_but_never_saved(api):
    result = fetch_json("fake", URL, {"q": "x"}, secret_params={"api_key": "FAKE-KEY"})
    assert "FAKE-KEY" in api[0].full_url
    assert "FAKE-KEY" not in result.url
    files = list(data_dir().rglob("*.json"))
    assert len(files) == 1
    assert "FAKE-KEY" not in files[0].read_text() + files[0].name
    assert "fake.edu" not in files[0].read_text()


def test_a_request_does_not_name_the_project(api):
    fetch_json("fake", URL, {"q": "x"}, body={"page": 1})
    sent = f"{api[0].full_url} {api[0].header_items()} {api[0].data}".lower()
    assert "python-research-client/1.0" in sent
    assert not any(word in sent for word in ("aggie", "atlas", "brandon", "btowns"))


def test_a_secret_is_not_in_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 429, "Too many", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    with pytest.raises(FetchError, match="429") as caught:
        fetch_json("fake", URL, secret_params={"api_key": "FAKE-KEY"})
    assert "FAKE-KEY" not in str(caught.value)
    assert not list(tmp_path.rglob("*"))


def test_emails_are_removed_everywhere():
    assert remove_emails(
        {"pi": ["Fake Person person@fake.edu"], "poEmail": "x@fake.gov", "text": "keep me "}
    ) == {"pi": ["Fake Person"], "text": "keep me "}


def test_only_https(api):
    with pytest.raises(ValueError, match="https"):
        fetch_json("fake", "http://api.example.com")


def test_a_source_is_saved_once_with_its_newest_date(db):
    now = datetime.now(UTC)
    first = save_source(db, URL, "Fake", now, "CC0")
    assert save_source(db, URL, "Fake", now - timedelta(days=1)) == first
    assert db.execute("SELECT license, fetched_at FROM sources").fetchall() == [("CC0", now)]
