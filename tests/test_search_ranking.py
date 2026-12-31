"""The search's promises. search/evaluation.py says how good the results are.

All data is FAKE.
"""

import pytest

from search.ranking import rank_researchers, split_topics
from tests.fake_research import add_fake_research


def test_results_are_limited_and_best_first(db):
    # One paper is not enough to be shown, so the first professor gets more.
    add_fake_research(db, many_papers=10)
    assert len(rank_researchers(db, "drones", limit=5)) <= 5
    assert len(rank_researchers(db, "paper", limit=1)) == 1
    scores = [item.score for item in rank_researchers(db, "paper", limit=5)]
    assert scores == sorted(scores, reverse=True)


def test_the_right_professor_comes_first(db):
    ids = add_fake_research(db)
    first = rank_researchers(db, "drones")[0]
    assert first.researcher_id == ids["ada"]
    # The page builds the reason from these, so they must be the records that fit.
    assert ids["drones"] in first.paper_ids


def test_nobody_is_returned_twice(db):
    add_fake_research(db, many_papers=10)
    found = [item.researcher_id for item in rank_researchers(db, "paper")]
    assert len(found) == len(set(found))


@pytest.mark.parametrize("query", ["the", "???", "it's a \"test\" & | ! :* (", "drones" * 80])
def test_odd_text_does_not_crash(db, query):
    add_fake_research(db)
    assert isinstance(rank_researchers(db, query), list)


@pytest.mark.parametrize("query", ["water", "opera singing", "c++"])
def test_nobody_is_shown_without_two_records_that_fit(db, query):
    add_fake_research(db)  # "water" is in one title, and the others are in none
    assert rank_researchers(db, query) == []


@pytest.mark.parametrize(
    ("query", "topics"),
    [
        ("I want to do research on drones, C++ and AI", ["drones", "C++", "AI"]),
        ("embedded systems", ["embedded systems"]),
        ("undergraduate research opportunities", []),
    ],
)
def test_a_list_is_split_into_topics(query, topics):
    assert split_topics(query) == topics


def test_somebody_with_more_papers_does_not_win_by_adding_them_up(db):
    ids = add_fake_research(db, many_papers=30)
    score = {r.researcher_id: r.score for r in rank_researchers(db, "robotics")}
    assert score[ids["ada"]] <= 1
