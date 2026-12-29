"""Read grants from the database. Every query here hides closed grants."""

from dataclasses import dataclass
from datetime import date, timedelta

import psycopg
from psycopg.rows import dict_row

PAGE_SIZE = 25

# The only definition of "open" in SQL. today comes from deadlines.today_eastern()
# at the moment the page is viewed, not from when the grant was loaded.
OPEN = "o.still_listed AND (o.closes_on IS NULL OR o.closes_on >= %(today)s)"


@dataclass(frozen=True)
class Filters:
    agency: str = ""
    title: str = ""
    # A number of days from today, "none" for no deadline listed, or "" for all.
    deadline: str = ""


def _rows(conn: psycopg.Connection, sql: str, values: dict) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, values).fetchall()


def list_grants(conn: psycopg.Connection, today: date, filters: Filters, page: int = 1) -> dict:
    """One page of open grants, soonest deadline first. Not ranked by fit."""
    where = [OPEN]
    values = {"today": today, "size": PAGE_SIZE, "skip": (page - 1) * PAGE_SIZE}
    if filters.agency:
        where.append("o.agency = %(agency)s")
        values["agency"] = filters.agency
    if filters.title:
        # Plain "contains". strpos has no special characters, unlike LIKE's %.
        where.append("strpos(lower(o.title), lower(%(title)s)) > 0")
        values["title"] = filters.title
    if filters.deadline == "none":
        where.append("o.closes_on IS NULL")
    elif filters.deadline:
        where.append("o.closes_on <= %(last_day)s")
        values["last_day"] = today + timedelta(days=int(filters.deadline))
    condition = " AND ".join(where)
    total = _rows(conn, f"SELECT count(*) AS n FROM opportunities o WHERE {condition}", values)
    grants = _rows(
        conn,
        f"""SELECT o.id, o.title, o.agency, o.closes_on, o.award_floor, o.award_ceiling,
                   o.eligibility
            FROM opportunities o WHERE {condition}
            ORDER BY o.closes_on NULLS LAST, o.title, o.id
            LIMIT %(size)s OFFSET %(skip)s""",
        values,
    )
    return {"total": total[0]["n"], "grants": grants}


def list_agencies(conn: psycopg.Connection, today: date) -> list[str]:
    rows = _rows(
        conn,
        f"SELECT DISTINCT o.agency FROM opportunities o WHERE {OPEN} ORDER BY o.agency",
        {"today": today},
    )
    return [row["agency"] for row in rows]


def open_grants(conn: psycopg.Connection, today: date, ids: list[int] | None = None) -> list[dict]:
    """Full details of open grants, or of the open ones among ids, with their source."""
    chosen = "" if ids is None else "AND o.id = ANY(%(ids)s)"
    return _rows(
        conn,
        f"""SELECT o.*, s.url AS source_url, s.name AS source_name, s.fetched_at
            FROM opportunities o JOIN sources s ON s.id = o.source_id
            WHERE {OPEN} {chosen} ORDER BY o.id""",
        {"today": today, "ids": ids},
    )
