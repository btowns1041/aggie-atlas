"""Turn the records behind a search result into a reason a person can check.

The search says which papers and grants made a professor fit. This code looks
them up again and keeps only the ones really linked to that professor, so a
mistake in the search cannot show somebody else's paper as the reason. It adds
no words of its own about what the work means.
"""

from collections.abc import Sequence

import psycopg
from psycopg.rows import dict_row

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


def build_reason(
    conn: psycopg.Connection,
    researcher_id: int,
    paper_ids: Sequence[int],
    grant_ids: Sequence[int],
) -> dict | None:
    """The papers and grants behind one result, in the order the search gave them.

    None if none of them belong to this researcher, because then there is no
    reason to show.
    """
    papers = linked_papers(conn, researcher_id, paper_ids)
    grants = linked_grants(conn, researcher_id, grant_ids)
    if not papers and not grants:
        return None
    paper_order, grant_order = list(paper_ids), list(grant_ids)
    return {
        "papers": sorted(papers, key=lambda paper: paper_order.index(paper["id"])),
        "grants": sorted(grants, key=lambda grant: grant_order.index(grant["id"])),
    }
