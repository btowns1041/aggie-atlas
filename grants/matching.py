"""Phase 5, written by Brandon: which open grants fit a researcher?"""

from collections.abc import Sequence
from dataclasses import dataclass

import psycopg


@dataclass(frozen=True)
class GrantMatch:
    opportunity_id: int
    score: float  # higher is better
    # The researcher's own records that made it fit. The page builds the reason.
    paper_ids: tuple[int, ...]
    grant_ids: tuple[int, ...]


def match_grants(
    conn: psycopg.Connection,
    researcher_id: int,
    open_opportunity_ids: Sequence[int],
    limit: int = 10,
) -> list[GrantMatch]:
    """Return up to `limit` of the given open grants for one researcher, best first.

    The caller has already removed grants that are closed.
    """
    raise NotImplementedError("Brandon writes this in Phase 5")
