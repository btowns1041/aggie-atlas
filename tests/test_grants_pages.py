"""The grant pages, in a small app of their own. All grants here are FAKE."""

import importlib.util
import sys
from datetime import UTC, date, datetime, timedelta
from types import ModuleType

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.database import get_db
from grant_matching.matching import GrantMatch
from loaders.sources import save_source

# web/db.py and web/layout.py come from Phase 4. Until its branch is merged,
# simple stand-ins let this file run. After the merge the real ones are used.
if importlib.util.find_spec("web.layout") is None:
    layout, database = ModuleType("web.layout"), ModuleType("web.db")
    layout.render_page = lambda title, fragment, script=None, active="": f"{title} {script}"
    database.get_conn = get_db
    sys.modules.update({"web.layout": layout, "web.db": database})

from web.routes import grants as module  # noqa: E402

TODAY = date(2027, 1, 7)


@pytest.fixture
def client(db):
    app = FastAPI()
    app.include_router(module.router)
    app.dependency_overrides[module.get_conn] = lambda: db
    app.dependency_overrides[module.get_today] = lambda: TODAY
    return TestClient(app)


@pytest.fixture
def source_id(db):
    return save_source(db, "https://example.com/fake", "FAKE source", datetime.now(UTC))


@pytest.fixture
def add_grant(db, source_id):
    def _add(title, closes_on=None, agency="FAKE Agency", **more):
        number = db.execute("SELECT count(*) FROM opportunities").fetchone()[0]
        return db.execute(
            "INSERT INTO opportunities (grants_gov_id, opportunity_number, title, agency,"
            " closes_on, description, source_id) VALUES (%s, 'FAKE', %s, %s, %s, %s, %s)"
            " RETURNING id",
            (str(number), title, agency, closes_on, more.get("description"), source_id),
        ).fetchone()[0]

    return _add


@pytest.fixture
def professor(db, source_id):
    return db.execute("INSERT INTO researchers (name, department, source_id)"
                      " VALUES ('Fake Person', 'Fake Department', %s) RETURNING id",
                      (source_id,)).fetchone()[0]


@pytest.fixture
def add_paper(db, source_id):
    """A FAKE paper, confirmed as owner's paper unless owner is None."""
    def _add(title, owner):
        paper = db.execute("INSERT INTO papers (openalex_id, title, source_id)"
                           " VALUES (%s, %s, %s) RETURNING id",
                           (title, title, source_id)).fetchone()[0]
        if owner:
            match = db.execute(
                "INSERT INTO name_matches (researcher_id, outside_system, outside_id,"
                " outside_name, status, decided_at, source_id)"
                " VALUES (%s, 'openalex', %s, 'Fake Person', 'confirmed', now(), %s)"
                " RETURNING id", (owner, title, source_id)).fetchone()[0]
            db.execute("INSERT INTO researcher_papers (researcher_id, paper_id, name_match_id)"
                       " VALUES (%s, %s, %s)", (owner, paper, match))
        return paper

    return _add


def titles(client, **filters):
    answer = client.get("/api/grants", params=filters)
    assert answer.status_code == 200
    return [grant["title"] for grant in answer.json()["grants"]]


def test_closed_grants_never_show_and_the_soonest_comes_first(client, add_grant):
    add_grant("no deadline")
    add_grant("later", TODAY + timedelta(days=40))
    add_grant("today", TODAY)
    closed = add_grant("yesterday", TODAY - timedelta(days=1))
    assert titles(client) == ["today", "later", "no deadline"]
    assert client.get(f"/api/grants/{closed}").status_code == 404


def test_a_grant_closes_without_loading_again(client, add_grant):
    grant = add_grant("today", TODAY)
    assert client.get(f"/api/grants/{grant}").status_code == 200
    client.app.dependency_overrides[module.get_today] = lambda: TODAY + timedelta(days=1)
    assert client.get(f"/api/grants/{grant}").status_code == 404
    assert titles(client) == []


def test_filters(client, add_grant):
    add_grant("100% Robots", TODAY + timedelta(days=5), agency="A")
    add_grant("robots too", TODAY + timedelta(days=60), agency="B")
    add_grant("Water", None, agency="B")
    assert titles(client, title="ROBOTS") == ["100% Robots", "robots too"]
    assert titles(client, title="0% r") == ["100% Robots"]
    assert titles(client, title="%") == ["100% Robots"]
    assert titles(client, agency="B") == ["robots too", "Water"]
    assert titles(client, deadline="30") == ["100% Robots"]
    assert titles(client, deadline="none") == ["Water"]
    assert titles(client, agency="B", title="robots") == ["robots too"]
    assert titles(client, title="' OR 1=1 --") == []
    assert client.get("/api/grants").json()["agencies"] == ["A", "B"]


def test_pages(client, add_grant):
    for number in range(27):
        add_grant(f"grant {number:02}")
    first = client.get("/api/grants").json()
    assert (first["total"], len(first["grants"])) == (27, 25)
    assert titles(client, page=2) == ["grant 25", "grant 26"]


@pytest.mark.parametrize("bad", ["deadline=31", "page=0", "title=%00", "agency=%00"])
def test_odd_filters_are_refused(client, bad):
    assert client.get(f"/api/grants?{bad}").status_code == 422


def test_detail_keeps_outside_text_as_data(client, add_grant):
    grant = add_grant("<script>alert(1)</script>", description="<img src=x onerror=alert(1)>")
    answer = client.get(f"/api/grants/{grant}")
    assert answer.headers["content-type"] == "application/json"
    assert answer.json()["title"] == "<script>alert(1)</script>"
    assert answer.json()["source"]["url"] == "https://example.com/fake"
    # The page itself holds no grant text at all.
    page = client.get(f"/grants/{grant}")
    assert page.status_code == 200 and "alert(1)" not in page.text


def test_our_scripts_never_build_html_from_text():
    folder = module.__file__.replace("routes/grants.py", "static/grants")
    from pathlib import Path

    scripts = list(Path(folder).glob("*.js"))
    assert scripts
    for script in scripts:
        text = script.read_text()
        assert not any(word in text for word in ("innerHTML", "insertAdjacentHTML", "outerHTML"))


@pytest.mark.parametrize("grant_id", [0, 999, 99999999999])
def test_unknown_grant(client, grant_id):
    assert client.get(f"/api/grants/{grant_id}").status_code == 404


def test_pages_open(client):
    assert client.get("/grants").status_code == 200
    assert client.get("/grants/matches").status_code == 200


# Matches


def test_says_so_while_matching_is_not_built(client, monkeypatch, add_grant, professor):
    def not_built(*args):
        raise NotImplementedError

    monkeypatch.setattr(module, "match_grants", not_built)
    add_grant("open")
    answer = client.get("/api/grants/matches", params={"researcher_id": professor}).json()
    assert answer == {"built": False, "open_grants": 1, "matches": [], "without_reason": 0}


def test_matches_show_real_reasons_and_only_open_grants(
    client, monkeypatch, add_grant, add_paper, professor
):
    good, no_reason = add_grant("good", TODAY), add_grant("no reason")
    closed = add_grant("closed", TODAY - timedelta(days=1))
    mine = add_paper("FAKE paper by them", professor)
    not_mine = add_paper("FAKE paper by somebody else", None)
    given = []

    def fake_matcher(conn, researcher_id, open_ids, limit):
        given.extend(open_ids)
        return [GrantMatch(closed, 3.0, (mine,), ()), GrantMatch(good, 2.0, (mine, not_mine), ()),
                GrantMatch(no_reason, 1.0, (not_mine,), ())]

    monkeypatch.setattr(module, "match_grants", fake_matcher)
    answer = client.get("/api/grants/matches", params={"researcher_id": professor}).json()
    assert given == [good, no_reason]
    assert [match["title"] for match in answer["matches"]] == ["good"]
    assert answer["matches"][0]["closes_on"] == TODAY.isoformat()
    assert [r["title"] for r in answer["matches"][0]["reasons"]] == ["FAKE paper by them"]
    assert answer["without_reason"] == 1


def test_matches_for_an_unknown_professor(client):
    assert client.get("/api/grants/matches?researcher_id=999").status_code == 404


def test_professor_list(client, professor):
    assert client.get("/api/grants/researchers").json() == [
        {"id": professor, "name": "Fake Person", "department": "Fake Department"}]


# Ratings


def test_a_rating_is_saved_without_names(client, db, add_grant):
    grant = add_grant("rated")
    body = {"opportunity_id": grant, "rating": "bad"}
    assert client.post("/api/grants/ratings", json=body).status_code == 201
    saved = db.execute("SELECT tester_type, query, result_type, result_id, rating"
                       " FROM result_ratings").fetchall()
    assert saved == [("professor", "grant match", "Opportunity", grant, "bad")]


def test_wrong_ratings_are_refused(client, db, add_grant):
    grant = add_grant("rated")
    for body, code in [
        ({"opportunity_id": grant, "rating": "great"}, 422),
        ({"opportunity_id": grant, "rating": "good", "name": "Somebody"}, 422),
        ({"opportunity_id": grant + 1, "rating": "good"}, 404),
    ]:
        assert client.post("/api/grants/ratings", json=body).status_code == code
    assert db.execute("SELECT count(*) FROM result_ratings").fetchone() == (0,)
