"""Turn the records behind a match into a reason a person can check.

The search and the grant matcher say which papers and grants made a professor
fit. This code looks them up again and keeps only the ones confirmed as that
professor's, so a mistake in the matching cannot show somebody else's paper as
the reason. It adds no words of its own about what the work means.
"""

import logging
from collections.abc import Iterable, Sequence
from typing import Protocol

import psycopg
from psycopg.rows import dict_row

log = logging.getLogger(__name__)
SOURCE = "json_build_object('url', s.url, 'name', s.name, 'fetched_at', s.fetched_at) AS source"


def linked_papers(
    conn: psycopg.Connection, researcher_id: int, only: Sequence[int] | None = None
) -> list[dict]:
    """This researcher's papers, newest first. `only` narrows it to those ids."""
    with conn.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            f"SELECT p.id, p.title, p.year, {SOURCE}"
            " FROM researcher_papers rp JOIN papers p ON p.id = rp.paper_id"
            " JOIN sources s ON s.id = p.source_id"
            " WHERE rp.researcher_id = %(researcher)s"
            " AND (%(only)s::int[] IS NULL OR p.id = ANY(%(only)s::int[]))"
            " ORDER BY p.year DESC NULLS LAST, p.id DESC",
            {"researcher": researcher_id, "only": None if only is None else list(only)},
        ).fetchall()


def linked_grants(
    conn: psycopg.Connection, researcher_id: int, only: Sequence[int] | None = None
) -> list[dict]:
    """This researcher's grants, newest first. `only` narrows it to those ids."""
    with conn.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            f"SELECT g.id, g.title, g.award_number, g.funder, g.starts_on, g.ends_on, rg.role,"
            f" {SOURCE}"
            " FROM researcher_grants rg JOIN grants g ON g.id = rg.grant_id"
            " JOIN sources s ON s.id = g.source_id"
            " WHERE rg.researcher_id = %(researcher)s"
            " AND (%(only)s::int[] IS NULL OR g.id = ANY(%(only)s::int[]))"
            " ORDER BY g.starts_on DESC NULLS LAST, g.id DESC",
            {"researcher": researcher_id, "only": None if only is None else list(only)},
        ).fetchall()


class Match(Protocol):
    """What the search and the grant matcher both return: the records behind it."""

    paper_ids: Sequence[int]
    grant_ids: Sequence[int]


def with_reasons[M: Match](
    conn: psycopg.Connection, matches: Iterable[tuple[int, M]]
) -> tuple[list[tuple[M, dict]], int]:
    """Pair each match with its reason, and count the matches that have none.

    `matches` holds (researcher id, match) pairs. Every match a page shows needs
    a reason a person can check, so one without a reason is left out. The matches,
    and the "papers" and "grants" in each reason, stay in the order given.
    """
    explained, without_reason = [], 0
    for researcher_id, match in matches:
        papers = linked_papers(conn, researcher_id, match.paper_ids)
        grants = linked_grants(conn, researcher_id, match.grant_ids)
        if not papers and not grants:
            log.warning("A match for researcher %s has no paper or grant to show", researcher_id)
            without_reason += 1
            continue
        papers.sort(key=lambda paper: match.paper_ids.index(paper["id"]))
        grants.sort(key=lambda grant: match.grant_ids.index(grant["id"]))
        explained.append((match, {"papers": papers, "grants": grants}))
    return explained, without_reason
