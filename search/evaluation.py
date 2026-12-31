"""Phase 4: how good are the search results?"""

from collections.abc import Collection, Sequence

SHOWN = 5  # the page shows at most five professors


def score_results(result_ids: Sequence[int], good_ids: Collection[int]) -> float:
    """Score one search, from 0 (worst) to 1 (best).

    result_ids: the researchers the search returned, best first, at most five.
    good_ids: the researchers that a person labeled as good for this interest.

    The share of the places that hold a good professor. There are as many places as
    results, or as good professors that could have been shown, whichever is more. So
    both a wrong name and a missing one cost something, and a perfect search always
    gets 1, even when only two professors fit.

    When nobody is good, the only right answer is an empty list.
    """
    good, shown = set(good_ids), list(result_ids)[:SHOWN]
    if not good:
        return 0.0 if shown else 1.0
    return len(good.intersection(shown)) / max(len(shown), min(SHOWN, len(good)))


def random_score(good_count: int, people: int) -> float:
    """What five random professors would score on average, to compare with."""
    if not good_count:
        return 0.0
    shown = min(SHOWN, people)
    return shown * good_count / people / max(shown, min(SHOWN, good_count))
