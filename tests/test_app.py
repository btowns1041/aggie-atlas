import re
from contextlib import contextmanager

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from db.connection import connect
from web import database
from web.app import app

ORIGIN = "http://localhost"
client = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
RATING = {
    "tester_type": "student", "query": "FAKE drones", "result_type": "Researcher",
    "result_id": 1, "rating": "good",
}
COMPANY = {
    "name": "FAKE Widgets", "majors": "Computer Science", "topics": "FAKE Robotics",
    "job_page_url": "https://widgets.example/jobs", "source_url": "https://fair.example/list",
    "last_checked_on": "2026-01-01",
}


def test_pages_open():
    for page in ("/", "/grants/", "/internships/", "/common.js", "/style.css"):
        assert client.get(page).status_code == 200


def test_a_rating_is_saved(saved_db):
    assert client.post("/api/ratings", json=RATING).status_code == 201
    row = saved_db.execute("SELECT tester_type, query, rating FROM result_ratings").fetchone()
    assert row == ("student", "FAKE drones", "good")


def test_a_rating_cannot_carry_a_name(saved_db):
    assert client.post("/api/ratings", json={**RATING, "name": "Fake"}).status_code == 422
    assert client.post("/api/ratings", json={**RATING, "query": "  "}).status_code == 422


def test_every_answer_blocks_scripts_from_elsewhere():
    for address in ("/", "/api/ratings"):
        policy = client.get(address).headers["Content-Security-Policy"]
        assert "script-src 'self'" in policy
        assert "unsafe-inline" not in policy


def test_other_host_names_are_refused():
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400


def changing_routes():
    """Every address in the app that takes something other than a read."""
    for route in iter_route_contexts(app.routes):
        for method in (route.methods or set()) - {"GET", "HEAD", "OPTIONS"}:
            yield method, re.sub(r"{[^}]*}", "1", route.path)


@pytest.mark.parametrize("headers, status", [
    ({"Origin": "https://evil.example"}, 403),
    ({"Origin": "null"}, 403),
    ({"Origin": ""}, 403),
    ({}, 403),
    ({"Origin": "http://localhost:3000"}, 403),
    ({"Origin": ORIGIN, "Content-Type": "text/plain"}, 415),
    ({"Origin": ORIGIN, "Content-Type": "application/x-www-form-urlencoded"}, 415),
])
def test_no_route_lets_another_website_change_anything(headers, status):
    """New routes are checked too. A failure names the one that skips the guard."""
    routes = sorted(changing_routes())
    assert ("POST", "/api/ratings") in routes
    bare = TestClient(app, base_url=ORIGIN)
    headers = {"Content-Type": "application/json", **headers}
    answers = {
        route: bare.request(*route, content="{}", headers=headers).status_code for route in routes
    }
    assert answers == dict.fromkeys(routes, status)


@pytest.mark.parametrize("address, body, table", [
    ("/api/ratings", RATING, "result_ratings"),
    ("/api/internships/companies", COMPANY, "companies"),
])
def test_a_failed_save_is_not_reported_as_saved(saved_db, monkeypatch, address, body, table):
    @contextmanager
    def fails_when_saving():
        with connect() as conn:
            yield conn
            raise RuntimeError("FAKE failure while saving")

    monkeypatch.setattr(database, "connect", fails_when_saving)
    quiet = TestClient(
        app, base_url=ORIGIN, headers={"Origin": ORIGIN}, raise_server_exceptions=False
    )
    assert quiet.post(address, json=body).status_code == 500
    assert saved_db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


@pytest.mark.parametrize("address, body", [
    ("/api/ratings", {**RATING, "query": "FAKE\x00drones"}),
    ("/api/review/researchers/1/papers/1", {"verdict": "wrong", "note": "FAKE\x00"}),
    *(("/api/internships/companies", {**COMPANY, field: "FAKE\x00"}) for field in COMPANY),
])
def test_a_zero_byte_is_refused_before_saving(saved_db, address, body):
    answer = client.post(address, json=body)
    assert answer.status_code == 422
    # From the shared check, so every page refuses it the same way.
    assert "not allowed" in answer.json()["detail"][0]["msg"]


@pytest.mark.parametrize("address", [
    "/api/research/search?q=%00", "/api/grants?title=%00", "/api/grants?agency=%00",
    "/api/internships/topic-check?typed=%00",
])
def test_a_zero_byte_is_refused_in_a_search(address):
    answer = client.get(address)
    assert answer.status_code == 422
    assert "not allowed" in answer.json()["detail"][0]["msg"]
