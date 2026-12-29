"""Phase 4, written by Brandon: which researchers fit a student's interest?"""

from dataclasses import dataclass

import psycopg


@dataclass(frozen=True)
class RankedResearcher:
    researcher_id: int
    score: float  # higher is better
    # The records that made this person fit. The page builds the reason from them.
    paper_ids: tuple[int, ...]
    grant_ids: tuple[int, ...]


def rank_researchers(
    conn: psycopg.Connection, query: str, limit: int = 5
) -> list[RankedResearcher]:
    """Return up to `limit` researchers for the interest typed, best first."""
    raise NotImplementedError("Brandon writes this in Phase 4")
