"""The search measure, with answers worked out by hand."""

from itertools import combinations

import pytest

from search.evaluation import random_score, score_results


def test_all_good_is_one():
    assert score_results([1, 2, 3, 4, 5], {1, 2, 3, 4, 5}) == 1


def test_none_good_is_zero():
    assert score_results([1, 2, 3, 4, 5], {8, 9}) == 0


def test_more_good_results_score_higher():
    good = {1, 2, 3, 4, 5}
    assert score_results([1, 2, 3, 8, 9], good) > score_results([1, 7, 6, 8, 9], good)


def test_a_perfect_search_gets_one_even_when_only_two_fit():
    assert score_results([1, 2], {1, 2}) == 1


def test_a_perfect_search_gets_one_when_more_than_five_fit():
    assert score_results([1, 2, 3, 4, 5], set(range(1, 11))) == 1


def test_wrong_and_missing_professors_both_cost():
    assert score_results([1, 2, 8, 9, 7], {1, 2}) == pytest.approx(2 / 5)
    assert score_results([1], {1, 2}) == pytest.approx(1 / 2)
    assert score_results([], {1, 2}) == 0


def test_when_nobody_fits_only_an_empty_list_is_right():
    assert score_results([], set()) == 1
    assert score_results([1], set()) == 0


@pytest.mark.parametrize("good_count", [0, 1, 2, 5, 6])
def test_the_random_score_is_the_average_over_every_possible_pick(good_count):
    good = set(range(good_count))
    picks = list(combinations(range(7), 5))
    average = sum(score_results(pick, good) for pick in picks) / len(picks)
    assert random_score(good_count, 7) == pytest.approx(average)
