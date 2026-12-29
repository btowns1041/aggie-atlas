"""Read our researchers and the outside records that the loaders already saved."""

import psycopg
from psycopg.rows import dict_row

from labeling.records import Outside, Researcher, Work, researcher_key

PAPERS_SHOWN = 5


def read_researchers(conn: psycopg.Connection) -> list[Researcher]:
    papers: dict[int, list[Work]] = {}
    for researcher_id, title, year, openalex_id in conn.execute(
        "SELECT rp.researcher_id, p.title, p.year, p.openalex_id"
        " FROM researcher_papers rp JOIN papers p ON p.id = rp.paper_id"
        " ORDER BY p.year DESC NULLS LAST, p.id"
    ):
        works = papers.setdefault(researcher_id, [])
        if len(works) < PAPERS_SHOWN:
            works.append(Work(title, year, f"https://openalex.org/{openalex_id}"))

    with conn.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(
            "SELECT r.id, r.name, r.department, r.profile_url,"
            " s.url AS source_url, s.fetched_at"
            " FROM researchers r JOIN sources s ON s.id = r.source_id ORDER BY r.id"
        ).fetchall()
    return [
        Researcher(
            name=row["name"],
            department=row["department"],
            profile_url=row["profile_url"],
            source_url=row["source_url"],
            fetched_at=row["fetched_at"].isoformat(),
            works=tuple(papers.get(row["id"], ())),
        )
        for row in rows
    ]


def read_outside_records(conn: psycopg.Connection) -> list[Outside]:
    """Every saved outside record once, even if it was suggested for two people.

    The suggested, confirmed or rejected status is not read, so it cannot sway
    the labels.
    """

    def outside(system, outside_id, name, evidence, source_url, fetched_at) -> Outside:
        return Outside(system, outside_id, name, evidence, source_url, fetched_at.isoformat())

    rows = conn.execute(
        "SELECT DISTINCT ON (m.outside_system, m.outside_id, m.outside_name)"
        " m.outside_system, m.outside_id, m.outside_name, m.evidence, s.url, s.fetched_at"
        " FROM name_matches m JOIN sources s ON s.id = m.source_id"
        " ORDER BY m.outside_system, m.outside_id, m.outside_name, m.id"
    ).fetchall()
    return [outside(*row) for row in rows]


def read_award_names(conn: psycopg.Connection) -> dict[tuple[str, str], str]:
    """{(researcher key, award number): the one name saved for that award}"""
    rows = conn.execute(
        "SELECT r.name, r.department, m.outside_id, m.outside_name FROM name_matches m"
        " JOIN researchers r ON r.id = m.researcher_id WHERE m.outside_system = 'nsf'"
    )
    return {
        (researcher_key(name, department), award): outside_name
        for name, department, award, outside_name in rows
    }
