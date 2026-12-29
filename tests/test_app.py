from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)
RATING = {
    "tester_type": "student", "query": "FAKE drones", "result_type": "Researcher",
    "result_id": 1, "rating": "good",
}


def test_pages_open():
    for page in ("/", "/grants.html", "/companies.html", "/common.js", "/style.css"):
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
