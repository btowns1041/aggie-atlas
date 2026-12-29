"""The review page's data. Everyone and everything here is FAKE.

The rules for matches are tested in tests/test_matches.py. These tests cover what
the page is told, what it must never be told, and that choices are really saved.
"""

import pytest
from fastapi.testclient import TestClient

from tests.fake_matches import add_grant, add_match, add_paper, add_person, statuses
from web.app import app

ORIGIN = "http://localhost"
client = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})


def look(person):
    answer = client.get(f"/api/review/researchers/{person}")
    assert answer.status_code == 200
    return answer.json()


def decide(match, status):
    return client.post(f"/api/review/matches/{match}", json={"status": status})


def check(person, paper, **body):
    return client.post(f"/api/review/researchers/{person}/papers/{paper}", json=body)


@pytest.fixture
def person(saved_db):
    return add_person(saved_db)


@pytest.fixture
def loaded(saved_db, person):
    """Two confirmed records: an author with one paper, and an award with its grant."""
    match = add_match(saved_db, person, status="confirmed")
    award = add_match(saved_db, person, "FAKE-1", system="nsf", status="confirmed")
    add_grant(saved_db, person, "FAKE-1")
    return {"match": match, "award": award, "paper": add_paper(saved_db, match)}


def test_records_keep_their_order_and_the_score_stays_hidden(saved_db, person):
    first, second = add_match(saved_db, person, "A1"), add_match(saved_db, person, "A2")
    saved_db.execute("UPDATE name_matches SET score = id * 0.1")
    decide(second, "confirmed")
    shown = look(person)["matches"]
    assert [match["id"] for match in shown] == [first, second]
    assert "score" not in str(shown)
    assert {"url", "name", "fetched_at"} == set(shown[0]["source"])


def test_the_page_says_what_a_rejection_removes_and_then_that_is_removed(person, loaded):
    counts = [(m["papers_to_remove"], m["grants_to_remove"]) for m in look(person)["matches"]]
    assert counts == [(1, 0), (0, 1)]
    assert decide(loaded["match"], "rejected").json() == {"papers_removed": 1, "grants_removed": 0}
    assert decide(loaded["award"], "rejected").json() == {"papers_removed": 0, "grants_removed": 1}
    after = look(person)
    assert after["papers"] == []
    assert [m["status"] for m in after["matches"]] == ["rejected", "rejected"]
    counts = [(m["papers_to_remove"], m["grants_to_remove"]) for m in after["matches"]]
    assert counts == [(0, 0), (0, 0)]


def test_a_decision_can_be_undone(saved_db, person):
    match = add_match(saved_db, person)
    decide(match, "rejected")
    decide(match, "suggested")
    assert statuses(saved_db) == ["suggested"]


def test_a_refused_decision_explains_itself_and_changes_nothing(saved_db, person):
    other = add_person(saved_db, "FAKE Other")
    mine = add_match(saved_db, person)
    add_match(saved_db, other, status="confirmed")
    answer = decide(mine, "confirmed")
    assert answer.status_code == 409
    assert "FAKE Other" in answer.json()["detail"]
    assert statuses(saved_db) == ["suggested", "confirmed"]


def test_a_paper_marked_wrong_leaves_the_professor_and_keeps_its_note(person, loaded):
    assert check(person, loaded["paper"], verdict="wrong", note="FAKE note").json() == {
        "linked": False
    }
    paper = look(person)["papers"][0]
    assert (paper["verdict"], paper["note"], paper["linked"]) == ("wrong", "FAKE note", False)
    assert check(person, loaded["paper"], verdict="correct").json() == {"linked": True}


def test_another_professors_paper_cannot_be_checked(saved_db, loaded):
    stranger = add_person(saved_db, "FAKE Stranger")
    assert check(stranger, loaded["paper"], verdict="wrong").status_code == 409
    assert saved_db.execute("SELECT count(*) FROM paper_checks").fetchone() == (0,)


def test_the_load_command_appears_only_for_confirmed_records(saved_db, person):
    paper_record = add_match(saved_db, person)
    add_match(saved_db, person, "award1", system="nsf")
    assert look(person)["load"] == []
    decide(paper_record, "confirmed")
    assert look(person)["load"] == [{
        "records": "papers",
        "command": f".venv/bin/python -m loaders.openalex papers --researcher {person}",
    }]


def test_progress(saved_db, person, loaded):
    add_match(saved_db, person, "A2")
    check(person, loaded["paper"], verdict="correct")
    row = client.get("/api/review/researchers").json()[0]
    assert (row["matches_decided"], row["matches_total"]) == (2, 3)
    assert (row["papers_checked"], row["papers_total"]) == (1, 1)


@pytest.mark.parametrize("status", ["maybe", "", None])
def test_only_the_three_decisions_exist(saved_db, person, status):
    match = add_match(saved_db, person)
    assert decide(match, status).status_code == 422
    assert statuses(saved_db) == ["suggested"]


def test_unknown_professor(saved_db):
    assert client.get("/api/review/researchers/999").status_code == 404


def test_the_page_opens_without_inline_scripts():
    page = client.get("/review/")
    assert page.status_code == 200
    assert "<script>" not in page.text and "style=" not in page.text
