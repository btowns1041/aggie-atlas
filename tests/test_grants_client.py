"""The Grants.gov client, with made-up answers instead of live calls."""

import json
from datetime import date

import pytest

from grants import client as module
from grants.client import Client, GrantsGovError

DAY = date(2026, 12, 29)


class FakeApi:
    """FAKE grants numbered 1 to total."""

    def __init__(self, total=5):
        self.total = total
        self.bodies = []

    def __call__(self, endpoint, body):
        self.bodies.append(body)
        if endpoint == "search2":
            first = body["startRecordNum"]
            ids = range(1, self.total + 1)[first : first + body["rows"]]
            data = {"hitCount": self.total, "oppHits": [{"id": str(i)} for i in ids],
                    "errorMsgs": []}
        else:
            data = {"id": body["opportunityId"], "errorMessages": []}
        return {"errorcode": 0, "msg": "ok", "token": "short-lived", "data": data}


@pytest.fixture
def small_pages(monkeypatch):
    monkeypatch.setattr(module, "ROWS", 2)


def test_reads_every_page_once_then_uses_the_saved_files(tmp_path, small_pages):
    api = FakeApi(total=5)
    hits = Client(tmp_path, post=api, pause=0).list_open(DAY)
    assert [h["id"] for h in hits] == ["1", "2", "3", "4", "5"]
    assert [b["startRecordNum"] for b in api.bodies] == [0, 2, 4]

    again = FakeApi()
    assert Client(tmp_path, post=again, pause=0).list_open(DAY) == hits
    assert again.bodies == []


def test_asks_for_the_codes_that_nsf_uses(tmp_path):
    api = FakeApi()
    Client(tmp_path, post=api, pause=0).list_open(DAY)
    assert api.bodies[0]["eligibilities"] == "06|25|99"


def test_a_missing_grant_in_the_list_is_an_error(tmp_path, small_pages):
    def repeats(endpoint, body):
        answer = FakeApi(total=4)(endpoint, body)
        answer["data"]["oppHits"] = [{"id": "1"}, {"id": "2"}]
        return answer

    with pytest.raises(GrantsGovError, match="Expected 4 grants but got 2"):
        Client(tmp_path, post=repeats, pause=0).list_open(DAY)


def test_details_are_saved_without_the_token_and_not_fetched_twice(tmp_path):
    api = FakeApi()
    client = Client(tmp_path, post=api, pause=0)
    first = client.details("7")
    assert client.details("7") == first
    assert len(api.bodies) == 1
    assert "token" not in json.loads((tmp_path / "details" / "7.json").read_text())


def test_details_are_fetched_again_when_old_or_changed(tmp_path):
    api = FakeApi()
    client = Client(tmp_path, post=api, pause=0)
    client.details("7")
    client.details("7", changed=lambda data: True)
    client.details("7", max_age_days=-1)
    assert len(api.bodies) == 3


def test_an_unknown_grant_is_an_error_and_is_not_saved(tmp_path):
    def missing(endpoint, body):
        return {"errorcode": 0, "msg": "ok", "data": {"errorMessages": ["no record found"]}}

    with pytest.raises(GrantsGovError, match="no record found"):
        Client(tmp_path, post=missing, pause=0).details("999")
    assert not list(tmp_path.rglob("*.json"))


def test_an_odd_id_cannot_choose_a_file_path(tmp_path):
    with pytest.raises(ValueError):
        Client(tmp_path, post=FakeApi(), pause=0).details("../../secrets")
