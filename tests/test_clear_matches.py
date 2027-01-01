"""The rule that accepts clear matches. All people and records are FAKE."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from loaders.matches import decide
from matching import clear
from tests.fake_matches import add_match, add_person
from web.app import app

YEAR = datetime.now(UTC).year


def schools(*names, year=YEAR):
    return {"schools": [{"name": name, "years": [year]} for name in names], "other_names": [],
            "works_count": 20}


HERE = schools(clear.SCHOOL)
ELSEWHERE = schools("FAKE College")


def paper(*authors, subfield=None, here=False):
    """A FAKE paper by A1 and others, as OpenAlex sends it."""
    school = [{"id": f"https://openalex.org/{clear.NCAT}"}] if here else []
    people = [{"author": {"id": "https://openalex.org/A1"}, "institutions": school}]
    people += [{"author": {"id": f"https://openalex.org/{name}"}} for name in authors]
    topic = {"subfield": {"id": subfield}} if subfield else None
    return {"authorships": people, "primary_topic": topic}


@pytest.fixture(autouse=True)
def papers(monkeypatch):
    """What each record holds. No test asks OpenAlex. Without an entry, all is well."""
    held = {}
    monkeypatch.setattr(clear, "fetch_all_papers", lambda author, _: held.get(author, ["fine"]))
    real = clear.unlinked_share
    monkeypatch.setattr(clear, "unlinked_share",
                        lambda a, s, p: 0.0 if p == ["fine"] else real(a, s, p))
    return held


@pytest.fixture
def ada(db):
    return add_person(db, "Ada Fakename")


def add(db, person, number, name="Ada Fakename", evidence=HERE, system="openalex"):
    return add_match(db, person, number, system=system, name=name, evidence=evidence)


def saved(db, match):
    return db.execute(
        "SELECT status, decided_by FROM name_matches WHERE id = %s", (match,)
    ).fetchone()


def test_a_clear_record_and_its_awards_are_accepted(db, ada):
    author = add(db, ada, "A1", "Ada B. Fakename")
    award = add(db, ada, "1", system="nsf", evidence={"role": "lead"})
    result = clear.accept_clear(db)
    assert [row["id"] for row in result.accept] == [author, award]
    assert saved(db, author) == saved(db, award) == ("confirmed", "rule")
    assert clear.accept_clear(db).accept == []


def test_looking_first_saves_nothing(db, ada):
    match = add(db, ada, "A1")
    assert [row["id"] for row in clear.plan(db).accept] == [match]
    assert saved(db, match) == ("suggested", None)


@pytest.mark.parametrize(("name", "evidence"), [
    ("A. Fakename", HERE),  # only an initial
    ("Ada Fakename", ELSEWHERE),
    ("Ada Fakename", schools(clear.SCHOOL, "FAKE College")),  # two schools at once
    ("Ada Fakename", schools(clear.SCHOOL, year=YEAR - 4)),  # too old
    ("Ada Fakename", {"schools": []}),
    ("Ada Fakename", HERE | {"works_count": clear.FEWEST_PAPERS - 1}),  # tiny
])
def test_an_unclear_record_is_left_to_a_person(db, ada, name, evidence):
    match = add(db, ada, "A1", name, evidence)
    result = clear.accept_clear(db)
    assert result.accept == [] and [row["id"] for row in result.left] == [match]


def test_somebody_else_with_the_name_leaves_everything_to_a_person(db, ada):
    add(db, ada, "A1")
    add(db, ada, "1", system="nsf", evidence={"role": "lead"})
    add(db, ada, "A2", evidence=ELSEWHERE)
    assert clear.accept_clear(db).accept == []


def test_awards_wait_until_openalex_was_searched(db, ada):
    add(db, ada, "1", system="nsf", evidence={"role": "lead"})
    assert clear.accept_clear(db).accept == []


def test_a_tiny_record_waits_without_holding_up_the_others(db, ada):
    main, tiny = add(db, ada, "A1"), add(db, ada, "A2", evidence=HERE | {"works_count": 1})
    result = clear.accept_clear(db)
    assert [row["id"] for row in result.accept] == [main]
    assert [row["id"] for row in result.left] == [tiny]


def test_a_tiny_record_alone_does_not_clear_an_award(db, ada):
    add(db, ada, "A1", evidence=HERE | {"works_count": 1})
    add(db, ada, "1", system="nsf", evidence={"role": "lead"})
    assert clear.accept_clear(db).accept == []


def test_a_record_with_other_peoples_papers_waits_with_its_awards(db, ada, papers):
    papers["A1"] = [paper("A7", here=True), paper("A8"), paper("A9")]
    record = add(db, ada, "A1")
    award = add(db, ada, "1", system="nsf", evidence={"role": "lead"})
    result = clear.accept_clear(db)
    assert result.accept == [] and [row["id"] for row in result.left] == [record, award]
    assert result.mixed == {record: pytest.approx(2 / 3)}


def test_papers_link_up_through_people_and_subjects_step_by_step():
    def share(*held):
        return clear.unlinked_share("A1", clear.NCAT, held)

    chain = [paper("A9", subfield="s2"), paper("A7", "A8"), paper("A8", subfield="s2")]
    assert share(*chain, paper("A7", here=True)) == 0
    assert share(paper("A7", here=True), paper("A8")) == 0.5
    assert share(paper("A7"), paper("A7")) == 1  # nothing names the school
    assert share() == 1


def test_two_professors_cannot_both_own_a_record(db, ada):
    add(db, ada, "A1")
    add(db, add_person(db, "Ada Q. Fakename"), "A1")
    assert clear.accept_clear(db).accept == []


@pytest.mark.parametrize("answer", ["rejected", "suggested"])
def test_a_persons_decision_or_undo_is_never_changed(db, ada, answer):
    match = add(db, ada, "A1")
    clear.accept_clear(db)
    decide(db, [match], answer)
    assert clear.accept_clear(db).accept == []
    assert saved(db, match) == (answer, "person")


@pytest.mark.parametrize("label", ["different", "unsure"])
def test_a_label_that_is_not_yes_stops_it(db, ada, label):
    match = add(db, ada, "A1")
    db.execute("INSERT INTO match_labels (name_match_id, label, labeled_by)"
               " VALUES (%s, %s, 'FAKE')", (match, label))
    assert clear.accept_clear(db).accept == []


def test_it_takes_back_what_is_no_longer_clear_but_not_what_a_person_confirmed(db, ada):
    ours, theirs = add(db, ada, "A1"), add(db, ada, "A3")
    clear.accept_clear(db)
    decide(db, [theirs], "confirmed")  # a person agrees with this one
    add(db, ada, "A2", evidence=ELSEWHERE)
    assert [row["id"] for row in clear.accept_clear(db).take_back] == [ours]
    assert saved(db, ours) == ("suggested", None)
    assert saved(db, theirs) == ("confirmed", "person")


def test_the_check_ignores_decisions_and_counts_by_label(db, ada):
    right, missed = add(db, ada, "A1"), add(db, ada, "A2", "A. Fakename")
    for match in (right, missed):
        db.execute("INSERT INTO match_labels (name_match_id, label, labeled_by)"
                   " VALUES (%s, 'same', 'FAKE')", (match,))
    decide(db, [right], "rejected")
    assert clear.check(db, set_aside=False)["openalex"] == (1, 0, 1)


def test_the_review_page_says_when_nobody_looked(saved_db):
    person = add_person(saved_db, "Ada Fakename")
    match = add(saved_db, person, "A1")
    clear.accept_clear(saved_db)
    site = "http://localhost"
    client = TestClient(app, base_url=site, headers={"Origin": site})
    shown = client.get(f"/api/review/researchers/{person}").json()["matches"]
    assert [(m["status"], m["automatic"]) for m in shown] == [("confirmed", True)]
    client.post(f"/api/review/matches/{match}", json={"status": "confirmed"})
    shown = client.get(f"/api/review/researchers/{person}").json()["matches"]
    assert [(m["status"], m["automatic"]) for m in shown] == [("confirmed", False)]


def test_a_different_name_is_set_apart_and_never_rejected(db, ada):
    other = add(db, ada, "A1", "Bea Fakename")
    initial = add(db, ada, "A2", "A. Fakename")
    result = clear.accept_clear(db)
    assert [row["id"] for row in result.other_name] == [other]
    assert [row["id"] for row in result.left] == [initial]
    assert saved(db, other) == ("suggested", None)
    assert not clear.has_other_name("Ada Fakename", "B. Smith", {"other_names": ["Ada Fakename"]})
