"""Rules that any good version of the matching must follow, by meaning and by words.

They do not check whether the matches are good: only people's ratings can show
that. All records and the model are FAKE.
"""

from datetime import UTC, datetime

import pytest

from grants.matching import match_grants
from loaders.sources import save_source
from search import index


@pytest.fixture(params=["meaning", "words"], autouse=True)
def way(request, monkeypatch):
    """Run every test twice. By words is what happens when nothing is indexed."""
    # This FAKE model only knows water, dancing, and a little about everything.
    monkeypatch.setattr(index, "embed", lambda texts: [
        [0.8, 0.6, 0.0] if "water" in text.lower() else [0.1, 0.2, 0.97] for text in texts
    ])
    return request.param



@pytest.fixture
def fake(db, way):
    """FAKE: one professor with one past grant about water sensors, one professor
    with no records, and two open grants."""
    source = save_source(db, "https://example.com/fake", "FAKE source", datetime.now(UTC))

    def add(sql, *values):
        return db.execute(sql + " RETURNING id", values).fetchone()[0]

    person = "INSERT INTO researchers (name, department, source_id) VALUES (%s, 'Fake', %s)"
    professor, nobody = add(person, "Fake One", source), add(person, "Fake Two", source)
    award = add("INSERT INTO grants (award_number, title, abstract, funder, source_id)"
                " VALUES ('FAKE-1', 'Water sensors', 'Sensors that find lead in river water.',"
                " 'FAKE', %s)", source)
    match = add("INSERT INTO name_matches (researcher_id, outside_system, outside_id,"
                " outside_name, status, decided_at, source_id)"
                " VALUES (%s, 'nsf', 'FAKE-1', 'Fake One', 'confirmed', now(), %s)",
                professor, source)
    add("INSERT INTO researcher_grants (researcher_id, grant_id, name_match_id, role)"
        " VALUES (%s, %s, %s, 'lead')", professor, award, match)
    opportunity = ("INSERT INTO opportunities (grants_gov_id, opportunity_number, title, agency,"
                   " description, source_id) VALUES (%s, 'FAKE', %s, 'FAKE', %s, %s)")
    water = add(opportunity, "1", "Clean water monitoring", "Sensors for river water.", source)
    dance = add(opportunity, "2", "Community dance festivals", "Money for dancers.", source)
    if way == "meaning":
        index.update_index(db)
    return {"professor": professor, "nobody": nobody, "award": award,
            "water": water, "dance": dance}


def test_results_come_from_the_given_grants_best_first(db, fake):
    given = [fake["water"], fake["dance"]]
    results = match_grants(db, fake["professor"], given, limit=10)
    scores = [item.score for item in results]
    assert results
    assert {item.opportunity_id for item in results} <= set(given)
    assert scores == sorted(scores, reverse=True)


def test_never_returns_a_grant_that_was_not_given(db, fake):
    results = match_grants(db, fake["professor"], [fake["dance"]], limit=10)
    assert fake["water"] not in {item.opportunity_id for item in results}
    assert match_grants(db, fake["professor"], [], limit=10) == []


def test_every_match_names_the_professors_own_records(db, fake):
    results = match_grants(db, fake["professor"], [fake["water"], fake["dance"]], limit=10)
    assert results
    for item in results:
        assert item.paper_ids or item.grant_ids
        assert set(item.grant_ids) <= {fake["award"]}


def test_an_easy_case(db, fake):
    results = match_grants(db, fake["professor"], [fake["dance"], fake["water"]], limit=10)
    assert results[0].opportunity_id == fake["water"]


def test_a_professor_with_no_records_gets_no_matches(db, fake):
    assert match_grants(db, fake["nobody"], [fake["water"], fake["dance"]], limit=10) == []


def test_respects_the_limit(db, fake):
    results = match_grants(db, fake["professor"], [fake["water"], fake["dance"]], limit=1)
    assert len(results) <= 1


def test_it_says_when_it_can_only_use_words(db, fake, way, caplog):
    match_grants(db, fake["professor"], [fake["water"]])
    assert ("by words only" in caplog.text) == (way == "words")


def test_no_common_words_means_no_match(db, fake, way):
    if way == "words":
        assert match_grants(db, fake["professor"], [fake["dance"]]) == []
