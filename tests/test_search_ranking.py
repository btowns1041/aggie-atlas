"""Brandon fills this in during Phase 4."""

import pytest

from search.ranking import rank_researchers


@pytest.mark.skip(reason="Phase 4: Brandon writes rank_researchers")
def test_results_are_limited_and_best_first(db):
    results = rank_researchers(db, "drones", limit=5)
    scores = [item.score for item in results]
    assert len(results) <= 5
    assert scores == sorted(scores, reverse=True)
