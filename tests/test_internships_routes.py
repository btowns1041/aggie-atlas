"""The web routes, in a small app of their own. Every company here is FAKE."""

import re
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from web.app import STATIC_DIR
from web.routes.internships import only_from_this_app, router

app = FastAPI()
app.include_router(router, prefix="/api/internships")
ORIGIN = "http://localhost"
client = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
COMPANIES = "/api/internships/companies"
FORM = {
    "name": "FAKE Widgets",
    "majors": "Computer Science",
    "topics": "Robotics",
    "job_page_url": "https://widgets.example/jobs",
    "source_url": "https://fair.example/list",
    "last_checked_on": "2026-01-01",
}


def add(**changes):
    return client.post(COMPANIES, json={**FORM, **changes})


def test_add_read_edit_and_mark_checked(saved_db):
    added = add()
    assert added.status_code == 201
    address = f"{COMPANIES}/{added.json()['id']}"

    company = client.get(address).json()["company"]
    assert (company["topics"], company["stale"]) == (["Robotics"], True)

    assert client.post(address, json={**FORM, "majors": "Biology; Art"}).status_code == 200
    assert client.get(address).json()["company"]["majors"] == ["Art", "Biology"]

    assert client.post(f"{address}/checked", json={}).status_code == 200
    company = client.get(address).json()["company"]
    assert (company["last_checked_on"], company["stale"]) == (date.today().isoformat(), False)


def test_problems_come_back_in_words(saved_db):
    answer = add(name="", job_page_url="javascript:alert(1)")

    assert answer.status_code == 422
    assert answer.json()["detail"].split("\n")[0] == "name is missing"
    assert saved_db.execute("SELECT count(*) FROM companies").fetchone()[0] == 0


def test_the_same_name_twice_is_refused(saved_db):
    add()
    other = add(name="FAKE Other").json()["id"]

    assert add(name="fake widgets").status_code == 409
    assert client.post(f"{COMPANIES}/{other}", json=FORM).status_code == 409


def test_missing_companies_are_404(saved_db):
    assert client.get(f"{COMPANIES}/99").status_code == 404
    assert client.post(f"{COMPANIES}/99", json=FORM).status_code == 404
    assert client.post(f"{COMPANIES}/99/checked", json={}).status_code == 404


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Origin": "https://evil.example"}, 403),
        ({"Origin": "null"}, 403),
        ({"Origin": ""}, 403),
        ({"Origin": "http://localhost:3000"}, 403),
        ({"Origin": "http://evil.example", "Host": "evil.example"}, 403),
        ({"Content-Type": "text/plain"}, 415),
        ({"Content-Type": "application/x-www-form-urlencoded"}, 415),
    ],
)
def test_other_websites_cannot_change_anything(saved_db, headers, status):
    company = add().json()["id"]
    for address in (COMPANIES, f"{COMPANIES}/{company}", f"{COMPANIES}/{company}/checked"):
        assert client.post(address, content="{}", headers=headers).status_code == status

    saved = saved_db.execute("SELECT last_checked_on FROM companies").fetchall()
    assert saved == [(date(2026, 1, 1),)]


def test_every_changing_route_is_protected():
    changing = [route for route in router.routes if route.methods - {"GET", "HEAD"}]
    assert len(changing) == 3
    for route in changing:
        assert only_from_this_app in [need.dependency for need in route.dependencies]


def test_filters_and_topic_check(saved_db):
    add()
    found = client.get(COMPANIES).json()
    topic = found["choices"]["topics"][0]["id"]

    assert len(client.get(COMPANIES, params={"topic_id": topic}).json()["companies"]) == 1
    assert client.get(COMPANIES, params={"topic_id": topic + 1}).json()["companies"] == []
    assert client.get(COMPANIES, params={"topic_id": "x"}).status_code == 422
    checked = client.get("/api/internships/topic-check", params={"typed": "Pottery"}).json()
    assert checked == {"matched": [], "unmatched": [{"typed": "Pottery", "suggestions": []}]}


def test_pages_keep_scripts_in_their_own_files():
    pages = list((STATIC_DIR / "internships").glob("*.html"))
    assert len(pages) == 3
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert re.findall(r"<script[^>]*>(.*?)</script>", text) == [""]
        assert "style=" not in text


def test_scripts_never_build_html_from_text():
    for script in (STATIC_DIR / "internships").glob("*.js"):
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML", script.read_text())
