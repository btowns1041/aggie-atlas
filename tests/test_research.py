import pytest
from fastapi.testclient import TestClient

from search import ranking
from search.ranking import RankedResearcher
from tests.fake_research import ATTACK, add_fake_research
from web.app import app

client = TestClient(app)


@pytest.fixture
def ranked(monkeypatch):
    """Stand in for Brandon's search with a FAKE, fixed answer."""

    def answer_with(*items):
        monkeypatch.setattr(ranking, "rank_researchers", lambda conn, query, limit: list(items))

    return answer_with


def test_an_unbuilt_search_says_so_and_shows_nobody(saved_db, monkeypatch):
    def not_built(conn, query, limit):
        raise NotImplementedError

    monkeypatch.setattr(ranking, "rank_researchers", not_built)
    add_fake_research(saved_db)
    body = client.get("/api/research/search", params={"q": "FAKE drones"}).json()
    assert body["built"] is False
    assert body["results"] == []


def test_results_carry_a_reason_and_sources(saved_db, ranked):
    ids = add_fake_research(saved_db)
    ranked(
        RankedResearcher(ids["bo"], 0.9, (ids["water"],), ()),
        RankedResearcher(ids["ada"], 0.5, (ids["drones"],), (ids["grant"],)),
    )
    body = client.get("/api/research/search", params={"q": " FAKE drones "}).json()
    assert body["query"] == "FAKE drones"
    bo, ada = body["results"]
    assert bo["researcher"]["takes_undergrads"] == "yes"
    assert bo["researcher"]["takes_undergrads_source"]["url"].endswith("bo-email")
    assert ada["researcher"]["takes_undergrads"] == "unknown"
    assert ada["researcher"]["takes_undergrads_source"] is None
    assert ada["reason"]["grants"][0]["award_number"] == "FAKE-001"


def test_results_without_a_real_reason_are_counted_not_shown(saved_db, ranked):
    ids = add_fake_research(saved_db)
    ranked(
        RankedResearcher(ids["bo"], 0.9, (ids["drones"],), ()),  # not Bo's paper
        RankedResearcher(999, 0.8, (ids["drones"],), ()),  # nobody
    )
    body = client.get("/api/research/search", params={"q": "FAKE"}).json()
    assert body["results"] == []
    assert body["without_reason"] == 2


def test_never_more_than_five_results(saved_db, ranked):
    ids = add_fake_research(saved_db)
    ranked(*[RankedResearcher(ids["ada"], 1.0, (ids["drones"],), ())] * 9)
    body = client.get("/api/research/search", params={"q": "FAKE"}).json()
    assert len(body["results"]) == 5


@pytest.mark.parametrize("query", ["", "   ", "x" * 501, "FAKE\x00drones"])
def test_unusable_searches_are_refused(query):
    assert client.get("/api/research/search", params={"q": query}).status_code == 422


def test_professor_page(saved_db):
    ids = add_fake_research(saved_db)
    body = client.get(f"/api/research/researchers/{ids['ada']}").json()
    assert [paper["id"] for paper in body["papers"]] == [ids["drones"], ids["attack"]]
    assert body["papers"][1]["title"] == ATTACK  # stored as is, the page escapes it
    assert body["grants"][0]["funder"] == "FAKE funder"
    assert body["topics"] == [{"id": ids["topic"], "name": "FAKE topic: robotics", "papers": 2}]
    assert client.get("/api/research/researchers/999").status_code == 404


def test_graph_route(saved_db):
    ids = add_fake_research(saved_db)
    body = client.get(f"/api/research/graph/Paper/{ids['drones']}").json()
    assert body["source"]["url"].endswith("paper-drones")
    assert client.get(f"/api/research/graph/Topic/{ids['topic']}").json()["source"] is None
    assert client.get("/api/research/graph/Paper/999").status_code == 404
    assert client.get("/api/research/graph/Nonsense/1").status_code == 404


@pytest.mark.parametrize("table", ["name_matches", "NameMatch", "result_ratings", "paper_checks"])
def test_hidden_tables_are_not_in_the_graph(table):
    assert client.get(f"/api/research/graph/{table}/1").status_code == 404


def test_pages_open():
    for page in ("/", "/research-professor.html", "/research-graph.html"):
        assert client.get(page).status_code == 200


def test_page_scripts_never_build_html_from_text():
    from web.app import STATIC_DIR

    for script in STATIC_DIR.rglob("*.js"):
        code = "\n".join(
            line for line in script.read_text().splitlines() if not line.strip().startswith("//")
        )
        for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            assert risky not in code, f"{script.name} uses {risky}"
