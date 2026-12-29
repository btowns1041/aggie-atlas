"""Brandon turns these on during Phase 4, and adds the cases he had to decide."""

import pytest

from search.evaluation import score_results

pytestmark = pytest.mark.skip(reason="Phase 4: Brandon writes score_results")


def test_all_good_is_one():
    assert score_results([1, 2, 3, 4, 5], {1, 2, 3, 4, 5}) == 1


def test_none_good_is_zero():
    assert score_results([1, 2, 3, 4, 5], {8, 9}) == 0


def test_more_good_results_score_higher():
    good = {1, 2, 3, 4, 5}
    assert score_results([1, 2, 3, 8, 9], good) > score_results([1, 7, 6, 8, 9], good)
