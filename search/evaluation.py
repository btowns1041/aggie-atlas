"""Phase 4, written by Brandon: how good are the search results?"""

from collections.abc import Collection, Sequence


def score_results(result_ids: Sequence[int], good_ids: Collection[int]) -> float:
    """Score one search, from 0 (worst) to 1 (best).

    result_ids: the researchers the search returned, best first, at most five.
    good_ids: the researchers that Brandon labeled as good for this interest.

    Decide first what to return when nobody is good, or when there are fewer
    than five good ones. docs/ML_PHASE4.md explains why that matters.
    """
    raise NotImplementedError("Brandon writes this in Phase 4")
