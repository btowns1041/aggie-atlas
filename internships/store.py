"""Read and save companies. Every value reaches SQL as a parameter.

Functions take an open connection and do not commit. The caller does.
"""

from datetime import UTC, date, datetime, time
from urllib.parse import urlsplit

import psycopg
from psycopg.rows import dict_row

from internships.topics import sort_typed_topics
from internships.validate import ALL_MAJORS, CompanyEntry
from loaders.sources import save_source

STALE_AFTER_DAYS = 60
EXAMPLE_PAPERS = 3


class NameTaken(Exception):
    """Another company already has this name."""


def is_stale(last_checked_on: date, today: date) -> bool:
    return (today - last_checked_on).days > STALE_AFTER_DAYS


# Topics


def paper_topic_names(conn: psycopg.Connection) -> list[str]:
    """Topics that at least one paper has. Only these can lead to a lab.

    The topics table also holds names typed for companies. Leaving those out
    keeps a typing mistake from matching itself the next time.
    """
    rows = conn.execute(
        "SELECT name FROM topics t"
        " WHERE EXISTS (SELECT 1 FROM paper_topics pt WHERE pt.topic_id = t.id)"
        " ORDER BY name"
    ).fetchall()
    return [row[0] for row in rows]


def _named_ids(conn: psycopg.Connection, table: str, names: list[str]) -> list[int]:
    """Ids for these names, adding the missing ones. table is never user text."""
    assert table in ("topics", "majors")
    ids = []
    for name in names:
        row = conn.execute(
            f"SELECT id FROM {table} WHERE lower(name) = lower(%s) ORDER BY name <> %s, id LIMIT 1",
            (name, name),
        ).fetchone()
        if row is None:
            row = conn.execute(
                f"INSERT INTO {table} (name) VALUES (%s) RETURNING id", (name,)
            ).fetchone()
        ids.append(row[0])
    return ids


def _set_links(
    conn: psycopg.Connection, company_id: int, link: str, column: str, ids: list[int]
) -> None:
    assert (link, column) in (("company_majors", "major_id"), ("company_topics", "topic_id"))
    conn.execute(
        f"DELETE FROM {link} WHERE company_id = %s AND {column} <> ALL(%s)", (company_id, ids)
    )
    conn.execute(
        f"INSERT INTO {link} (company_id, {column}) SELECT %s, unnest(%s::int[])"
        " ON CONFLICT DO NOTHING",
        (company_id, ids),
    )


# Saving


def _source_for(conn: psycopg.Connection, entry: CompanyEntry) -> int:
    # Keep the name if another part of the app already described this page.
    known = conn.execute("SELECT name FROM sources WHERE url = %s", (entry.source_url,)).fetchone()
    name = known[0] if known else urlsplit(entry.source_url).hostname
    # Noon UTC falls on the same calendar day everywhere in the US.
    read_at = datetime.combine(entry.last_checked_on, time(12), UTC)
    return save_source(conn, entry.source_url, name, read_at)


def save_company(
    conn: psycopg.Connection, entry: CompanyEntry, company_id: int | None = None
) -> int:
    """Add a company, or replace the one with company_id. Returns its id.

    Raises NameTaken, or LookupError when company_id does not exist.
    """
    taken = conn.execute(
        "SELECT 1 FROM companies WHERE lower(name) = lower(%s) AND id IS DISTINCT FROM %s",
        (entry.name, company_id),
    ).fetchone()
    if taken:
        raise NameTaken(entry.name)

    if company_id is None:
        company_id = conn.execute(
            "INSERT INTO companies (name, job_page_url, last_checked_on, source_id)"
            " VALUES (%s, %s, %s, %s) RETURNING id",
            (entry.name, entry.job_page_url, entry.last_checked_on, _source_for(conn, entry)),
        ).fetchone()[0]
    else:
        old = conn.execute(
            "SELECT s.id, s.url FROM companies c JOIN sources s ON s.id = c.source_id"
            " WHERE c.id = %s",
            (company_id,),
        ).fetchone()
        if old is None:
            raise LookupError(company_id)
        # Checking a job page again does not mean the source was read again, so
        # an unchanged source keeps its date.
        source_id = old[0] if old[1] == entry.source_url else _source_for(conn, entry)
        conn.execute(
            "UPDATE companies SET name = %s, job_page_url = %s, last_checked_on = %s,"
            " source_id = %s WHERE id = %s",
            (entry.name, entry.job_page_url, entry.last_checked_on, source_id, company_id),
        )

    matched, unmatched = sort_typed_topics(entry.topics, paper_topic_names(conn))
    topics = _named_ids(conn, "topics", [*matched, *unmatched])
    _set_links(conn, company_id, "company_topics", "topic_id", topics)
    majors = _named_ids(conn, "majors", list(entry.majors))
    _set_links(conn, company_id, "company_majors", "major_id", majors)
    return company_id


def import_company(conn: psycopg.Connection, entry: CompanyEntry) -> str:
    """Save one CSV row. Returns "added", "updated", "unchanged" or "kept".

    "kept" means the saved entry was checked more recently than the CSV row, so
    an old file cannot undo newer work.
    """
    found = conn.execute(
        "SELECT id, last_checked_on FROM companies WHERE lower(name) = lower(%s)", (entry.name,)
    ).fetchone()
    if found is None:
        save_company(conn, entry)
        return "added"
    company_id, saved_date = found
    if entry.last_checked_on < saved_date:
        return "kept"
    before = _facts(conn, company_id)
    save_company(conn, entry, company_id)
    return "unchanged" if _facts(conn, company_id) == before else "updated"


def _facts(conn: psycopg.Connection, company_id: int) -> tuple:
    return conn.execute(
        "SELECT name, job_page_url, last_checked_on, source_id,"
        " ARRAY(SELECT topic_id FROM company_topics WHERE company_id = c.id ORDER BY 1),"
        " ARRAY(SELECT major_id FROM company_majors WHERE company_id = c.id ORDER BY 1)"
        " FROM companies c WHERE id = %s",
        (company_id,),
    ).fetchone()


def mark_checked(conn: psycopg.Connection, company_id: int, today: date) -> bool:
    """Record that a person looked at the job page today. False if not found."""
    updated = conn.execute(
        "UPDATE companies SET last_checked_on = %s WHERE id = %s", (today, company_id)
    )
    return updated.rowcount == 1


# Reading

_COMPANY = """
    SELECT c.id, c.name, c.job_page_url, c.last_checked_on,
           json_build_object('url', s.url, 'name', s.name, 'fetched_at', s.fetched_at) AS source,
           ARRAY(SELECT m.name FROM company_majors cm JOIN majors m ON m.id = cm.major_id
                 WHERE cm.company_id = c.id ORDER BY lower(m.name)) AS majors,
           ARRAY(SELECT t.name FROM company_topics ct JOIN topics t ON t.id = ct.topic_id
                 WHERE ct.company_id = c.id ORDER BY lower(t.name)) AS topics
    FROM companies c JOIN sources s ON s.id = c.source_id
"""


def list_companies(
    conn: psycopg.Connection,
    today: date,
    major_id: int | None = None,
    topic_id: int | None = None,
) -> list[dict]:
    """Companies in alphabetical order.

    One that takes all majors fits every major. One with no majors listed is kept
    too, because it may take them. The page says that its majors are not listed.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            _COMPANY
            + """
            WHERE (%(major)s::int IS NULL
                   OR NOT EXISTS (SELECT 1 FROM company_majors WHERE company_id = c.id)
                   OR EXISTS (
                      SELECT 1 FROM company_majors cm JOIN majors m ON m.id = cm.major_id
                      WHERE cm.company_id = c.id
                        AND (m.id = %(major)s OR lower(m.name) = lower(%(all)s))))
              AND (%(topic)s::int IS NULL OR EXISTS (
                      SELECT 1 FROM company_topics ct
                      WHERE ct.company_id = c.id AND ct.topic_id = %(topic)s))
            ORDER BY lower(c.name)
            """,
            {"major": major_id, "topic": topic_id, "all": ALL_MAJORS},
        ).fetchall()
    return [{**row, "stale": is_stale(row["last_checked_on"], today)} for row in rows]


def get_company(conn: psycopg.Connection, company_id: int, today: date) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute(_COMPANY + " WHERE c.id = %s", (company_id,)).fetchone()
    return row and {**row, "stale": is_stale(row["last_checked_on"], today)}


def filter_choices(conn: psycopg.Connection) -> dict[str, list[dict]]:
    """Majors and topics that at least one company has."""
    with conn.cursor(row_factory=dict_row) as cur:
        majors = cur.execute(
            "SELECT id, name FROM majors m"
            " WHERE EXISTS (SELECT 1 FROM company_majors WHERE major_id = m.id)"
            " ORDER BY lower(name)"
        ).fetchall()
        topics = cur.execute(
            "SELECT id, name FROM topics t"
            " WHERE EXISTS (SELECT 1 FROM company_topics WHERE topic_id = t.id)"
            " ORDER BY lower(name)"
        ).fetchall()
    return {"majors": majors, "topics": topics}


def labs_sharing_a_topic(conn: psycopg.Connection, company_id: int) -> list[dict]:
    """Professors with a paper on one of the company's topics.

    An exact link through the shared topics table: company -> topic -> paper ->
    professor. No score. Professors and topics are alphabetical. Each topic
    comes with its number of papers and the newest few, so a person can check.
    """
    rows = conn.execute(
        """
        WITH shared AS (
            SELECT r.id AS researcher_id, t.name AS topic, p.title, p.year, s.url,
                   count(*) OVER same AS papers,
                   row_number() OVER (same ORDER BY p.year DESC NULLS LAST, p.id) AS place
            FROM company_topics ct
            JOIN topics t ON t.id = ct.topic_id
            JOIN paper_topics pt ON pt.topic_id = ct.topic_id
            JOIN researcher_papers rp ON rp.paper_id = pt.paper_id
            JOIN researchers r ON r.id = rp.researcher_id
            JOIN papers p ON p.id = pt.paper_id
            JOIN sources s ON s.id = p.source_id
            WHERE ct.company_id = %s
            WINDOW same AS (PARTITION BY r.id, t.id)
        )
        SELECT r.id, r.name, r.department, r.profile_url, r.takes_undergrads,
               rs.url, rs.name, rs.fetched_at,
               shared.topic, shared.papers, shared.title, shared.year, shared.url
        FROM shared
        JOIN researchers r ON r.id = shared.researcher_id
        JOIN sources rs ON rs.id = r.source_id
        WHERE place <= %s
        ORDER BY lower(r.name), r.id, lower(shared.topic), shared.topic, place
        """,
        (company_id, EXAMPLE_PAPERS),
    ).fetchall()
    labs: dict[int, dict] = {}
    for (
        researcher_id, name, department, profile_url, takes_undergrads,
        source_url, source_name, fetched_at, topic, papers, title, year, paper_url,
    ) in rows:  # fmt: skip
        lab = labs.setdefault(
            researcher_id,
            {
                "id": researcher_id,
                "name": name,
                "department": department,
                "profile_url": profile_url,
                "takes_undergrads": takes_undergrads,
                "source": {"url": source_url, "name": source_name, "fetched_at": fetched_at},
                "shared_topics": [],
            },
        )
        topics = lab["shared_topics"]
        if not topics or topics[-1]["name"] != topic:
            topics.append({"name": topic, "paper_count": papers, "papers": []})
        topics[-1]["papers"].append({"title": title, "year": year, "url": paper_url})
    return list(labs.values())
