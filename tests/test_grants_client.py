"""The Grants.gov client, with FAKE answers instead of live calls."""

from datetime import UTC, datetime, timedelta

import pytest

from grants import client
from grants.client import GrantsGovError, get_details, list_open
from loaders import fetch


class FakeApi:
    """FAKE grants numbered 1 to total. Stands in for the real network call."""

    def __init__(self, total=5):
        self.total = total
        self.bodies = []

    def __call__(self, url, params, body, secret_params):
        self.bodies.append(body)
        if url.endswith("search2"):
            first = body["startRecordNum"]
            ids = range(1, self.total + 1)[first : first + body["rows"]]
            data = {"hitCount": self.total, "oppHits": [{"id": str(i)} for i in ids]}
        else:
            data = {"id": body["opportunityId"], "synopsis": {}}
        return {"errorcode": 0, "msg": "ok", "token": "short-lived", "data": data}


@pytest.fixture
def api(monkeypatch, tmp_path):
    fake = FakeApi()
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(fetch, "_ask", fake)
    monkeypatch.setattr(client, "PAUSE_SECONDS", 0)
    monkeypatch.setattr(client, "ROWS", 2)
    return fake


def test_reads_every_page_then_uses_the_saved_copies(api):
    now = datetime.now(UTC)
    hits = list_open(now)
    assert [hit["id"] for hit in hits] == ["1", "2", "3", "4", "5"]
    assert [body["startRecordNum"] for body in api.bodies] == [0, 2, 4]
    assert list_open(now) == hits
    assert len(api.bodies) == 3


def test_the_list_is_asked_for_again_the_next_day_or_on_request(api):
    now = datetime.now(UTC)
    list_open(now)
    list_open(now + timedelta(days=1))
    assert len(api.bodies) == 6
    list_open(now, refresh=True)
    assert len(api.bodies) == 9


def test_asks_for_the_codes_that_nsf_uses(api):
    list_open(datetime.now(UTC))
    assert api.bodies[0]["eligibilities"] == "06|25|99"


def test_a_half_read_list_is_an_error(monkeypatch, api):
    def repeats(url, params, body, secret_params):
        answer = api(url, params, body, secret_params)
        answer["data"]["oppHits"] = [{"id": "1"}, {"id": "2"}]
        return answer

    monkeypatch.setattr(fetch, "_ask", repeats)
    with pytest.raises(GrantsGovError, match="Expected 5 grants but got 2"):
        list_open(datetime.now(UTC))


def test_an_empty_list_is_an_error(api):
    api.total = 0
    with pytest.raises(GrantsGovError):
        list_open(datetime.now(UTC))


def test_details_are_saved_without_the_token(api, tmp_path):
    now = datetime.now(UTC)
    assert not get_details("7", now).from_copy
    assert get_details("7", now).from_copy
    assert len(api.bodies) == 1
    assert "short-lived" not in "".join(f.read_text() for f in tmp_path.rglob("*.json"))


def test_details_are_fetched_again_when_old_or_changed(api):
    now = datetime.now(UTC)
    get_details("7", now)
    get_details("7", now, changed=lambda data: True)
    get_details("7", now + timedelta(days=31))
    assert len(api.bodies) == 3


def test_an_unknown_grant_is_an_error_and_is_not_saved(monkeypatch, api, tmp_path):
    def missing(*args):
        return {"errorcode": 0, "msg": "ok", "data": {"errorMessages": ["no record found"]}}

    monkeypatch.setattr(fetch, "_ask", missing)
    with pytest.raises(GrantsGovError, match="no record found"):
        get_details("999", datetime.now(UTC))
    assert not list(tmp_path.rglob("*.json"))
