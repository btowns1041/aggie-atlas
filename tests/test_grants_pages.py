"""The grant pages and their data. All grants here are FAKE."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from grants.matching import GrantMatch
from loaders.sources import save_source
from tests.fake_research import add_fake_research
from web.app import app
from web.database import get_db
from web.routes import grants as module

PAGES = Path(module.__file__).parent.parent / "static" / "grants"
TODAY = date(2027, 1, 7)


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: db)
    monkeypatch.setitem(app.dependency_overrides, module.get_today, lambda: TODAY)
    # 127.0.0.1, because the app may refuse other host names.
    return TestClient(app, base_url="http://127.0.0.1")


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


def test_a_grant_closes_without_loading_again(client, monkeypatch, add_grant):
    grant = add_grant("today", TODAY)
    assert client.get(f"/api/grants/{grant}").status_code == 200
    monkeypatch.setitem(
        app.dependency_overrides, module.get_today, lambda: TODAY + timedelta(days=1)
    )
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


def test_a_withdrawn_grant_never_shows(client, db, add_grant):
    grant = add_grant("withdrawn", TODAY + timedelta(days=9))
    db.execute("UPDATE opportunities SET still_listed = false")
    assert titles(client) == []
    assert client.get(f"/api/grants/{grant}").status_code == 404


def test_our_scripts_never_build_html_from_text():
    scripts = list(PAGES.glob("*.js"))
    assert scripts
    for script in scripts:
        text = script.read_text()
        assert not any(word in text for word in ("innerHTML", "insertAdjacentHTML", "outerHTML"))


@pytest.mark.parametrize("grant_id", [0, 999, 99999999999])
def test_unknown_grant(client, grant_id):
    assert client.get(f"/api/grants/{grant_id}").status_code == 404


def test_pages_open_and_have_no_inline_scripts(client):
    for page in ("/grants/", "/grants/detail.html", "/grants/matches.html"):
        answer = client.get(page)
        assert answer.status_code == 200
        assert "<script>" not in answer.text and "style=" not in answer.text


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


def test_reasons_keep_the_order_of_the_matcher(client, db, monkeypatch, add_grant):
    ids = add_fake_research(db)
    found = GrantMatch(add_grant("open"), 1.0, (ids["attack"], ids["drones"]), (ids["grant"],))
    for papers in (found.paper_ids, found.paper_ids[::-1]):
        match = replace(found, paper_ids=papers)
        monkeypatch.setattr(module, "match_grants", lambda *args, match=match: [match])
        answer = client.get("/api/grants/matches", params={"researcher_id": ids["ada"]}).json()
        reasons = answer["matches"][0]["reasons"]
        kinds_and_pages = [(r["kind"], r["source"]["url"].rsplit("/")[-1]) for r in reasons]
        pages = {ids["drones"]: "paper-drones", ids["attack"]: "paper-attack"}
        assert kinds_and_pages == [*(("paper", pages[i]) for i in papers), ("grant", "grant")]
        assert set(reasons[0]) == {"kind", "title", "source"}


def test_matches_for_an_unknown_professor(client):
    assert client.get("/api/grants/matches?researcher_id=999").status_code == 404


def test_professor_list(client, professor):
    assert client.get("/api/grants/researchers").json() == [
        {"id": professor, "name": "Fake Person", "department": "Fake Department"}]
