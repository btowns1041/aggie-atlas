"""Brandon fills this in during Phase 5."""

import pytest

from grant_matching.matching import match_grants


@pytest.mark.skip(reason="Phase 5: Brandon writes match_grants")
def test_results_come_from_the_given_grants_best_first(db):
    results = match_grants(db, researcher_id=1, open_opportunity_ids=[1, 2], limit=10)
    scores = [item.score for item in results]
    assert {item.opportunity_id for item in results} <= {1, 2}
    assert scores == sorted(scores, reverse=True)
