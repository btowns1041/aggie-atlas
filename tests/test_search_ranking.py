"""Brandon turns these on during Phase 4. They check the function's promises, not
how good the results are. search/evaluation.py is for that. All data is FAKE."""

import pytest

from search.ranking import rank_researchers
from tests.fake_research import add_fake_research

pytestmark = pytest.mark.skip(reason="Phase 4: Brandon writes rank_researchers")


def test_results_are_limited_and_best_first(db):
    add_fake_research(db)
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
