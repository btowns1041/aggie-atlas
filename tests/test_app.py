from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from db.connection import connect
from web.app import app
from web.routes import ratings

ORIGIN = "http://localhost"
client = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
RATING = {
    "tester_type": "student", "query": "FAKE drones", "result_type": "Researcher",
    "result_id": 1, "rating": "good",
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


def count_ratings(conn):
    return conn.execute("SELECT count(*) FROM result_ratings").fetchone()[0]


@pytest.mark.parametrize("headers, status", [
    ({"Origin": "https://evil.example"}, 403),
    ({"Origin": "null"}, 403),
    ({"Origin": ""}, 403),
    ({"Origin": "http://localhost:3000"}, 403),
    ({"Content-Type": "text/plain"}, 415),
])
def test_another_website_cannot_add_ratings(saved_db, headers, status):
    assert client.post("/api/ratings", json=RATING, headers=headers).status_code == status
    assert count_ratings(saved_db) == 0


def test_a_rating_without_an_origin_is_refused(saved_db):
    bare = TestClient(app, base_url=ORIGIN)
    assert bare.post("/api/ratings", json=RATING).status_code == 403
    assert count_ratings(saved_db) == 0


def test_a_failed_save_is_not_reported_as_saved(saved_db, monkeypatch):
    @contextmanager
    def fails_when_saving():
        with connect() as conn:
            yield conn
            raise RuntimeError("FAKE failure while saving")

    monkeypatch.setattr(ratings, "connect", fails_when_saving)
    quiet = TestClient(
        app, base_url=ORIGIN, headers={"Origin": ORIGIN}, raise_server_exceptions=False
    )
    assert quiet.post("/api/ratings", json=RATING).status_code == 500
    assert count_ratings(saved_db) == 0


def test_a_zero_byte_is_refused(saved_db):
    answer = client.post("/api/ratings", json={**RATING, "query": "FAKE\x00drones"})
    assert answer.status_code == 422
